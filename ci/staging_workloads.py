"""Render CloudFormation for the ECS services owned by the release workflow."""

import json

from ecs_release import API_SERVICES, OUTBOX_IMAGES, WORKER_IMAGES, WORKLOADS

DATABASE_SECRET_PARAMETERS = {
    image: f"{image.removesuffix('-service').title()}DbSecretArn"
    for image in API_SERVICES.values()
}


def ref(name):
    return {"Ref": name}


def sub(value):
    return {"Fn::Sub": value}


def attribute(resource, name):
    return {"Fn::GetAtt": [resource, name]}


def resource(kind, properties, reason, **options):
    return {
        "Type": kind,
        "Metadata": {"com.aws.cloudformation.Context": {"why": reason}},
        "Properties": properties,
        **options,
    }


def generated_secret(name, reason, *, json_key=None):
    generator = {"PasswordLength": 40, "ExcludePunctuation": True}
    if json_key:
        generator.update(SecretStringTemplate="{}", GenerateStringKey=json_key)
    return resource(
        "AWS::SecretsManager::Secret",
        {"Name": sub(f"${{AWS::StackName}}/{name}"), "GenerateSecretString": generator},
        reason,
        DeletionPolicy="Retain",
        UpdateReplacePolicy="Retain",
    )


def app_configuration(name, image):
    if name in {"frontend", "gateway"}:
        return {}, {}

    env = {
        "APP_ENV": ref("AppEnvironment"),
        "DEPLOYMENT_MODE": "distributed",
        "REDIS_URL": "redis://redis:6379/0",
        "JWT_ISSUER": "http://identity-service:8000",
        "JWT_AUDIENCE": "assistant-api",
        "JWKS_URL": "http://identity-service:8000/.well-known/jwks.json",
    }
    secrets = {"INTERNAL_SERVICE_TOKEN": ref("InternalToken")}
    if image.endswith("-service"):
        env["SERVICE_NAME"] = image
        secrets.update(
            DATABASE_URL=ref(DATABASE_SECRET_PARAMETERS[image]),
            RABBITMQ_URL=ref("RabbitConnection"),
        )
    if name in {"api-gateway", "agent-api", "agent-worker", "booking-api", "booking-worker"}:
        env.update(
            IDENTITY_SERVICE_URL="http://identity-service:8000",
            KNOWLEDGE_SERVICE_URL="http://knowledge-service:8000",
            TICKET_SERVICE_URL="http://ticket-service:8000",
            BOOKING_SERVICE_URL="http://booking-service:8000",
        )
    if name == "api-gateway":
        env["ORCHESTRATOR_SERVICE_URL"] = "http://conversation-service:8000"
    if name in {"knowledge-api", "knowledge-worker"}:
        env.update(
            QDRANT_URL={"Fn::If": ["UseQdrantCloud", ref("QdrantCloudUrl"), "http://qdrant:6333"]},
            QDRANT_COLLECTION=ref("QdrantCollection"),
            OBJECT_STORAGE_ENDPOINT=sub("https://s3.${AWS::Region}.${AWS::URLSuffix}"),
            OBJECT_STORAGE_BUCKET=ref("KnowledgeBucket"),
            OBJECT_STORAGE_USE_TASK_ROLE="true",
        )
    return env, secrets


def app_endpoint(name, image):
    if name in API_SERVICES:
        return 8000, "/health", image
    if name == "api-gateway":
        return 8000, "/health/live", name
    if name == "frontend":
        return 8080, "/", name
    if name == "gateway":
        return 8080, "/health/live", None
    return None, None, None


def app_resources(name, image):
    logical_name = "".join(part.title() for part in name.split("-"))
    env, secrets = app_configuration(name, image)
    port, health, alias = app_endpoint(name, image)
    container = {
        "Name": "app",
        "Image": sub(f"${{EcrRegistry}}/${{RepositoryPrefix}}/{image}:${{InitialImageTag}}"),
        "Essential": True,
        "Environment": [{"Name": key, "Value": value} for key, value in env.items()],
        "LogConfiguration": {
            "LogDriver": "awslogs",
            "Options": {
                "awslogs-group": ref("AppLogs"),
                "awslogs-region": ref("AWS::Region"),
                "awslogs-stream-prefix": name,
            },
        },
    }
    if secrets:
        container["Secrets"] = [
            {"Name": key, "ValueFrom": value} for key, value in secrets.items()
        ]
    if name in {"knowledge-api", "knowledge-worker"}:
        container["Secrets"].append({
            "Fn::If": [
                "UseQdrantCloud",
                {"Name": "QDRANT_API_KEY", "ValueFrom": sub("${QdrantSecretArn}:QDRANT_API_KEY::")},
                ref("AWS::NoValue"),
            ],
        })
    if name in WORKER_IMAGES:
        container["Command"] = ["python", "-m", "app.worker"]
    elif name in OUTBOX_IMAGES:
        container["Command"] = ["python", "-m", "app.infrastructure.messaging.outbox"]
    if port:
        container["PortMappings"] = [{"Name": "http", "ContainerPort": port}]
        url = f"http://127.0.0.1:{port}{health}"
        command = (
            ["CMD-SHELL", f"wget -q -O /dev/null {url}"]
            if port == 8080
            else ["CMD", "python", "-c", f"import urllib.request; urllib.request.urlopen('{url}', timeout=2)"]
        )
        container["HealthCheck"] = {
            "Command": command,
            "Interval": 20,
            "Timeout": 4,
            "Retries": 3,
            "StartPeriod": 30,
        }

    cpu, memory = "256", "512"
    if image == "knowledge-service":
        cpu, memory = "512", "2048"
    elif image == "agent-service":
        cpu, memory = "512", "1024"
    task = {
        "Type": "AWS::ECS::TaskDefinition",
        "Properties": {
            "Family": sub(f"${{ClusterName}}-{name}"),
            "Cpu": cpu,
            "Memory": memory,
            "NetworkMode": "awsvpc",
            "RequiresCompatibilities": ["FARGATE"],
            "RuntimePlatform": {"CpuArchitecture": "X86_64", "OperatingSystemFamily": "LINUX"},
            "ExecutionRoleArn": attribute("ExecutionRole", "Arn"),
            "ContainerDefinitions": [container],
        },
    }
    if name in {"knowledge-api", "knowledge-worker"}:
        task["Properties"]["TaskRoleArn"] = attribute("KnowledgeRole", "Arn")

    service_connect = {"Enabled": True, "Namespace": attribute("Namespace", "Arn")}
    if alias:
        service_connect["Services"] = [
            {"PortName": "http", "DiscoveryName": alias, "ClientAliases": [{"DnsName": alias, "Port": port}]}
        ]
    service = {
        "ServiceName": name,
        "Cluster": ref("ClusterName"),
        "LaunchType": "FARGATE",
        "DesiredCount": ref("InitialDesiredCount"),
        "TaskDefinition": ref(f"{logical_name}Task"),
        "NetworkConfiguration": {
            "AwsvpcConfiguration": {
                "AssignPublicIp": "DISABLED",
                "Subnets": ref("PrivateSubnetIds"),
                "SecurityGroups": [ref("WorkloadSecurityGroupId")],
            }
        },
        "DeploymentConfiguration": {
            "DeploymentCircuitBreaker": {"Enable": True, "Rollback": True},
            "MaximumPercent": 200,
            "MinimumHealthyPercent": 100,
        },
        "ServiceConnectConfiguration": service_connect,
    }
    if name == "gateway":
        service["LoadBalancers"] = [
            {"ContainerName": "app", "ContainerPort": 8080, "TargetGroupArn": ref("GatewayTargetGroupArn")}
        ]
    return {
        f"{logical_name}Task": task,
        f"{logical_name}Service": resource(
            "AWS::ECS::Service", service, f"Deploy {name} in the selected environment."
        ),
    }


def workload_template():
    project_arn = "arn:${AWS::Partition}"
    account_regions = "${AWS::Region}:${AWS::AccountId}"
    resources = {
        "Namespace": resource(
            "AWS::ServiceDiscovery::HttpNamespace",
            {"Name": ref("ClusterName")},
            "Expose the private service aliases through ECS Service Connect.",
        ),
        "AppLogs": resource(
            "AWS::Logs::LogGroup",
            {"LogGroupName": sub("/ecs/${ClusterName}/services"), "RetentionInDays": 14},
            "Keep logs for staging API and background tasks.",
        ),
        "InternalToken": generated_secret("internal-token", "Authenticate internal calls between application workloads."),
        "RabbitPassword": generated_secret("rabbitmq", "Authenticate the RabbitMQ application user.", json_key="password"),
        "KnowledgeBucket": resource(
            "AWS::S3::Bucket",
            {
                "BucketEncryption": {"ServerSideEncryptionConfiguration": [
                    {"ServerSideEncryptionByDefault": {"SSEAlgorithm": "AES256"}}
                ]},
                "VersioningConfiguration": {"Status": "Enabled"},
                "PublicAccessBlockConfiguration": {
                    "BlockPublicAcls": True,
                    "IgnorePublicAcls": True,
                    "BlockPublicPolicy": True,
                    "RestrictPublicBuckets": True,
                },
            },
            "Store staging documents in a private versioned bucket.",
            DeletionPolicy="Retain",
            UpdateReplacePolicy="Retain",
        ),
    }
    resources["RabbitConnection"] = resource(
        "AWS::SecretsManager::Secret",
        {
            "Name": sub("${AWS::StackName}/rabbitmq-url"),
            "SecretString": sub("amqp://app:{{resolve:secretsmanager:${RabbitPassword}:SecretString:password}}@rabbitmq:5672/app"),
        },
        "Provide the broker URL to application workloads through ECS secret injection.",
        DeletionPolicy="Retain",
        UpdateReplacePolicy="Retain",
    )
    resources["ExecutionRole"] = resource(
        "AWS::IAM::Role",
        {
            "AssumeRolePolicyDocument": {
                "Version": "2012-10-17",
                "Statement": [{
                    "Effect": "Allow",
                    "Action": "sts:AssumeRole",
                    "Principal": {"Service": "ecs-tasks.amazonaws.com"},
                    "Condition": {"StringEquals": {"aws:SourceAccount": ref("AWS::AccountId")}},
                }],
            },
            "Policies": [{
                "PolicyName": "RunStagingContainers",
                "PolicyDocument": {
                    "Version": "2012-10-17",
                    "Statement": [
                        {"Effect": "Allow", "Action": "ecr:GetAuthorizationToken", "Resource": "*"},
                        {
                            "Effect": "Allow",
                            "Action": ["ecr:BatchCheckLayerAvailability", "ecr:BatchGetImage", "ecr:GetDownloadUrlForLayer"],
                            "Resource": sub(f"{project_arn}:ecr:{account_regions}:repository/${{RepositoryPrefix}}/*"),
                        },
                        {
                            "Effect": "Allow",
                            "Action": ["logs:CreateLogStream", "logs:PutLogEvents"],
                            "Resource": attribute("AppLogs", "Arn"),
                        },
                        {
                            "Effect": "Allow",
                            "Action": "secretsmanager:GetSecretValue",
                            "Resource": [
                                *(ref(name) for name in DATABASE_SECRET_PARAMETERS.values()),
                                ref("InternalToken"),
                                ref("RabbitConnection"),
                                {"Fn::If": [
                                    "UseQdrantCloud", ref("QdrantSecretArn"), ref("AWS::NoValue")
                                ]},
                                {"Fn::If": [
                                    "AllowGoogleOAuth", ref("GoogleOAuthSecretArn"), ref("AWS::NoValue")
                                ]},
                            ],
                        },
                    ],
                },
            }],
        },
        "Let ECS retrieve immutable images and inject only this environment's credentials.",
    )
    resources["KnowledgeRole"] = resource(
        "AWS::IAM::Role",
        {
            "AssumeRolePolicyDocument": resources["ExecutionRole"]["Properties"]["AssumeRolePolicyDocument"],
            "Policies": [{
                "PolicyName": "KnowledgeDocuments",
                "PolicyDocument": {
                    "Version": "2012-10-17",
                    "Statement": [
                        {
                            "Effect": "Allow",
                            "Action": "s3:GetBucketLocation",
                            "Resource": attribute("KnowledgeBucket", "Arn"),
                        },
                        {
                            "Effect": "Allow",
                            "Action": ["s3:AbortMultipartUpload", "s3:GetObject", "s3:PutObject"],
                            "Resource": sub("${KnowledgeBucket.Arn}/*"),
                        },
                    ],
                },
            }],
        },
        "Permit the Knowledge API and worker to access only their document bucket.",
    )
    resources["KnowledgeBucketPolicy"] = resource(
        "AWS::S3::BucketPolicy",
        {
            "Bucket": ref("KnowledgeBucket"),
            "PolicyDocument": {
                "Version": "2012-10-17",
                "Statement": [{
                    "Effect": "Deny",
                    "Principal": "*",
                    "Action": "s3:*",
                    "Resource": [attribute("KnowledgeBucket", "Arn"), sub("${KnowledgeBucket.Arn}/*")],
                    "Condition": {"Bool": {"aws:SecureTransport": "false"}},
                }],
            },
        },
        "Require HTTPS for access to the staging document bucket.",
    )
    for name, image in WORKLOADS.items():
        resources.update(app_resources(name, image))

    return {
        "AWSTemplateFormatVersion": "2010-09-09",
        "Description": "Environment-specific ECS workloads for the release pipeline.",
        "Metadata": {
            "AWSToolsMetrics": {"AWSAgentToolkit": "aws-cloudformation@3"},
            "com.aws.cloudformation.Context": {
                "arch": "Task definitions select the release images and share environment configuration.",
                "must": ["Keep application tasks in private subnets and inject credentials at runtime."],
            },
        },
        "Parameters": {
            "ClusterName": {"Type": "String", "Default": "ai-study-roadmap-staging"},
            "AppEnvironment": {
                "Type": "String", "Default": "staging", "AllowedValues": ["staging", "production"],
            },
            "QdrantCloudUrl": {
                "Type": "String",
                "Default": "",
                "AllowedPattern": r"(^$|https://[a-z0-9.-]+\.cloud\.qdrant\.io(:443|:6333)?)",
            },
            "QdrantCollection": {
                "Type": "String", "Default": "fpt_policies", "AllowedPattern": "[a-zA-Z0-9_-]+",
            },
            "QdrantSecretArn": {"Type": "String", "Default": ""},
            "GoogleOAuthSecretArn": {"Type": "String", "Default": ""},
            "InitialImageTag": {"Type": "String", "AllowedPattern": "[a-f0-9]{40}"},
            "InitialDesiredCount": {"Type": "Number", "Default": 0, "AllowedValues": [0, 1]},
            "EcrRegistry": {"Type": "String"},
            "RepositoryPrefix": {"Type": "String", "Default": "ai-study-roadmap"},
            "PrivateSubnetIds": {"Type": "List<AWS::EC2::Subnet::Id>"},
            "WorkloadSecurityGroupId": {"Type": "AWS::EC2::SecurityGroup::Id"},
            "GatewayTargetGroupArn": {"Type": "String"},
            **{
                name: {"Type": "String", "AllowedPattern": "arn:[a-z-]+:secretsmanager:.*"}
                for name in DATABASE_SECRET_PARAMETERS.values()
            },
        },
        "Rules": {
            "CloudQdrantRequiresKey": {
                "RuleCondition": {"Fn::Not": [{"Fn::Equals": [ref("QdrantCloudUrl"), ""]}]},
                "Assertions": [{
                    "Assert": {"Fn::Not": [{"Fn::Equals": [ref("QdrantSecretArn"), ""]}]},
                    "AssertDescription": "Provide the Qdrant Cloud secret reference with its HTTPS URL.",
                }],
            },
        },
        "Conditions": {
            "UseQdrantCloud": {"Fn::Not": [{"Fn::Equals": [ref("QdrantCloudUrl"), ""]}]},
            "AllowGoogleOAuth": {"Fn::Not": [{"Fn::Equals": [ref("GoogleOAuthSecretArn"), ""]}]},
        },
        "Resources": resources,
        "Outputs": {
            "NamespaceArn": {"Value": attribute("Namespace", "Arn")},
            "ExecutionRoleArn": {"Value": attribute("ExecutionRole", "Arn")},
            "RabbitPasswordArn": {"Value": ref("RabbitPassword")},
            "KnowledgeRoleArn": {"Value": attribute("KnowledgeRole", "Arn")},
            "KnowledgeBucketName": {"Value": ref("KnowledgeBucket")},
        },
    }


if __name__ == "__main__":
    print(json.dumps(workload_template(), separators=(",", ":")))
