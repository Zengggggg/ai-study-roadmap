"""Render the private staging data services using the repository's RabbitMQ topology."""

import json
from pathlib import Path

from staging_workloads import attribute, ref, resource, sub

ROOT = Path(__file__).resolve().parents[1]
RABBITMQ = ROOT / "infrastructure" / "rabbitmq"

DATA_HOST_BOOTSTRAP = """#!/bin/bash
set -eu
volume_serial=$(printf '%s' '${VolumeId}' | tr -d '-')
for attempt in $(seq 1 90); do
  device=$(lsblk -ndo PATH,SERIAL | awk -v serial="$volume_serial" '$2 == serial { print $1 }')
  [ -n "$device" ] && break
  sleep 2
done
[ -b "$device" ]
if ! blkid -p "$device" >/dev/null; then
  mkfs.ext4 "$device"
fi
mkdir -p /var/lib/roadmap-data
volume_uuid=$(blkid -s UUID -o value "$device")
if ! grep -q "^UUID=$volume_uuid " /etc/fstab; then
  printf 'UUID=%s /var/lib/roadmap-data ext4 defaults,nofail 0 2\\n' "$volume_uuid" >> /etc/fstab
fi
mountpoint -q /var/lib/roadmap-data || mount /var/lib/roadmap-data
install -d -m 0750 -o 999 -g 999 /var/lib/roadmap-data/rabbitmq
install -d -m 0750 -o 1000 -g 1000 /var/lib/roadmap-data/qdrant
cat >> /etc/ecs/ecs.config <<'ECS_CONFIG'
ECS_CLUSTER=${ClusterName}
ECS_INSTANCE_ATTRIBUTES={"staging-data":"true"}
ECS_AWSVPC_BLOCK_IMDS=true
ECS_ENABLE_AWSLOGS_EXECUTIONROLE_OVERRIDE=true
ECS_CONFIG
systemctl enable --now --no-block ecs.service
"""


def broker_bootstrap():
    topology = (RABBITMQ / "definitions.json").read_text(encoding="utf-8")
    config = (RABBITMQ / "rabbitmq.conf").read_text(encoding="utf-8")
    bootstrap = (RABBITMQ / "bootstrap-rabbitmq.sh").read_text(encoding="utf-8")
    return (
        f"cat > /etc/rabbitmq/definitions.template.json <<'TOPOLOGY'\n{topology.rstrip()}\nTOPOLOGY\n"
        f"cat > /etc/rabbitmq/rabbitmq.conf <<'CONFIG'\n{config.rstrip()}\nCONFIG\n"
        f"cat > /tmp/bootstrap-rabbitmq.sh <<'BOOTSTRAP'\n{bootstrap.rstrip()}\nBOOTSTRAP\n"
        "exec /bin/sh /tmp/bootstrap-rabbitmq.sh rabbitmq-server"
    )


def container(name, image, port, memory, **options):
    return {
        "Name": name,
        "Image": image,
        "Essential": True,
        "MemoryReservation": memory,
        "PortMappings": [{"Name": name, "ContainerPort": port}],
        "LogConfiguration": {
            "LogDriver": "awslogs",
            "Options": {
                "awslogs-group": ref("DataLogs"),
                "awslogs-region": ref("AWS::Region"),
                "awslogs-stream-prefix": name,
            },
        },
        **options,
    }


def dependencies_template(environment="staging", *, include_qdrant=True):
    if environment not in {"staging", "production"}:
        raise ValueError("Use staging or production for the dependency environment.")
    subnet = ref("DataSubnetId")
    data_volume = {"Fn::If": ["CreateDataVolume", ref("DataVolume"), ref("ExistingDataVolumeId")]}
    resources = {
        "DataVolume": resource(
            "AWS::EC2::Volume",
            {"AvailabilityZone": ref("DataAvailabilityZone"), "Encrypted": True, "Size": 30, "VolumeType": "gp3"},
            "Keep RabbitMQ and Qdrant data on encrypted block storage.",
            Condition="CreateDataVolume",
            DeletionPolicy="RetainExceptOnCreate",
            UpdateReplacePolicy="Retain",
        ),
        "HostSecurityGroup": resource(
            "AWS::EC2::SecurityGroup",
            {"GroupDescription": "Private ECS dependency host", "VpcId": ref("VpcId")},
            "Run the private ECS data host without inbound management ports.",
        ),
        "DataLogs": resource(
            "AWS::Logs::LogGroup",
            {"LogGroupName": sub("/ecs/${AWS::StackName}"), "RetentionInDays": 14},
            "Collect RabbitMQ, Redis and Qdrant logs.",
        ),
    }
    ingress_ports = {"RabbitMq": 5672, "Redis": 6379}
    if include_qdrant:
        ingress_ports["Qdrant"] = 6333
    for name, port in ingress_ports.items():
        resources[f"{name}Ingress"] = resource(
            "AWS::EC2::SecurityGroupIngress",
            {
                "GroupId": ref("WorkloadSecurityGroupId"),
                "SourceSecurityGroupId": ref("WorkloadSecurityGroupId"),
                "IpProtocol": "tcp",
                "FromPort": port,
                "ToPort": port,
            },
            f"Allow only staging workloads to reach the private {name} service.",
        )

    resources["InstanceRole"] = resource(
        "AWS::IAM::Role",
        {
            "AssumeRolePolicyDocument": {
                "Version": "2012-10-17",
                "Statement": [{
                    "Effect": "Allow",
                    "Action": "sts:AssumeRole",
                    "Principal": {"Service": "ec2.amazonaws.com"},
                }],
            },
            "ManagedPolicyArns": [
                sub("arn:${AWS::Partition}:iam::aws:policy/service-role/AmazonEC2ContainerServiceforEC2Role"),
                sub("arn:${AWS::Partition}:iam::aws:policy/AmazonSSMManagedInstanceCore"),
            ],
        },
        "Register the data host with ECS and manage it through Systems Manager.",
    )
    resources["InstanceProfile"] = resource(
        "AWS::IAM::InstanceProfile",
        {"Roles": [ref("InstanceRole")]},
        "Make instance management credentials available to the ECS host.",
    )
    resources["HostTemplate"] = resource(
        "AWS::EC2::LaunchTemplate",
        {"LaunchTemplateData": {
            "ImageId": ref("EcsOptimizedAmi"),
            "InstanceType": ref("InstanceType"),
            "MetadataOptions": {"HttpTokens": "required", "HttpPutResponseHopLimit": 1},
            "IamInstanceProfile": {"Arn": attribute("InstanceProfile", "Arn")},
            "UserData": {"Fn::Base64": {"Fn::Sub": [
                DATA_HOST_BOOTSTRAP.replace('"staging-data"', f'"{environment}-data"'),
                {"VolumeId": data_volume},
            ]}},
            "BlockDeviceMappings": [{
                "DeviceName": "/dev/xvda",
                "Ebs": {"DeleteOnTermination": True, "Encrypted": True, "VolumeType": "gp3"},
            }],
            "NetworkInterfaces": [{
                "DeviceIndex": 0,
                "AssociatePublicIpAddress": False,
                "Groups": [ref("HostSecurityGroup")],
                "SubnetId": subnet,
            }],
        }},
        "Launch the ECS-optimized data host in a private subnet with IMDSv2.",
    )
    resources["DataHost"] = resource(
        "AWS::EC2::Instance",
        {
            "LaunchTemplate": {"LaunchTemplateId": ref("HostTemplate"), "Version": attribute("HostTemplate", "LatestVersionNumber")},
            "Tags": [{"Key": "Name", "Value": ref("AWS::StackName")}],
        },
        "Provide ECS capacity for staging services that need block storage.",
    )
    resources["DataVolumeAttachment"] = resource(
        "AWS::EC2::VolumeAttachment",
        {"Device": "/dev/sdf", "InstanceId": ref("DataHost"), "VolumeId": data_volume},
        "Mount the retained data volume on the ECS data host.",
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
                "PolicyName": "DataServiceExecution",
                "PolicyDocument": {
                    "Version": "2012-10-17",
                    "Statement": [
                        {"Effect": "Allow", "Action": "secretsmanager:GetSecretValue", "Resource": ref("RabbitPasswordArn")},
                        {
                            "Effect": "Allow",
                            "Action": ["logs:CreateLogStream", "logs:PutLogEvents"],
                            "Resource": attribute("DataLogs", "Arn"),
                        },
                    ],
                },
            }],
        },
        "Inject the RabbitMQ password and publish task logs.",
    )

    rabbit = container(
        "rabbitmq",
        "rabbitmq:4.1.8-management-alpine",
        5672,
        768,
        EntryPoint=["/bin/sh", "-eu", "-c"],
        Command=[broker_bootstrap()],
        Environment=[
            {"Name": "RABBITMQ_DEFAULT_USER", "Value": "app"},
            {"Name": "RABBITMQ_DEFAULT_VHOST", "Value": "app"},
            {"Name": "RABBITMQ_NODENAME", "Value": "rabbit@localhost"},
        ],
        Secrets=[{"Name": "RABBITMQ_DEFAULT_PASS", "ValueFrom": sub("${RabbitPasswordArn}:password::")}],
        MountPoints=[{"SourceVolume": "rabbitmq", "ContainerPath": "/var/lib/rabbitmq"}],
        HealthCheck={
            "Command": ["CMD-SHELL", "rabbitmq-diagnostics -q ping"],
            "Interval": 15,
            "Timeout": 10,
            "Retries": 4,
            "StartPeriod": 60,
        },
    )
    redis = container(
        "redis", "redis:8.2-alpine", 6379, 192,
        Command=["redis-server", "--save", "", "--appendonly", "no", "--maxmemory", "128mb", "--maxmemory-policy", "allkeys-lru"],
        HealthCheck={"Command": ["CMD", "redis-cli", "ping"], "Interval": 15, "Timeout": 4, "Retries": 3},
    )
    qdrant = container(
        "qdrant", "qdrant/qdrant:v1.15.4", 6333, 768,
        MountPoints=[{"SourceVolume": "qdrant", "ContainerPath": "/qdrant/storage"}],
    )
    resources["DataTask"] = resource(
        "AWS::ECS::TaskDefinition",
        {
            "Family": ref("AWS::StackName"),
            "NetworkMode": "awsvpc",
            "RequiresCompatibilities": ["EC2"],
            "ExecutionRoleArn": attribute("ExecutionRole", "Arn"),
            "ContainerDefinitions": [rabbit, redis, *([qdrant] if include_qdrant else [])],
            "Volumes": [
                {"Name": name, "Host": {"SourcePath": f"/var/lib/roadmap-data/{name}"}}
                for name in (("rabbitmq", "qdrant") if include_qdrant else ("rabbitmq",))
            ],
        },
        "Run private data dependencies with persisted storage where needed.",
    )
    resources["DataService"] = resource(
        "AWS::ECS::Service",
        {
            "ServiceName": f"{environment}-dependencies",
            "Cluster": ref("ClusterName"),
            "LaunchType": "EC2",
            "DesiredCount": 1,
            "TaskDefinition": ref("DataTask"),
            "PlacementConstraints": [
                {"Type": "memberOf", "Expression": f"attribute:{environment}-data == true"}
            ],
            "DeploymentConfiguration": {
                "DeploymentCircuitBreaker": {"Enable": True, "Rollback": True},
                "MinimumHealthyPercent": 0,
                "MaximumPercent": 100,
            },
            "NetworkConfiguration": {"AwsvpcConfiguration": {
                "Subnets": [subnet],
                "SecurityGroups": [ref("WorkloadSecurityGroupId")],
            }},
            "ServiceConnectConfiguration": {
                "Enabled": True,
                "Namespace": ref("NamespaceArn"),
                "Services": [
                    {"PortName": name, "DiscoveryName": name, "ClientAliases": [{"DnsName": name, "Port": port}]}
                    for name, port in (
                        {"rabbitmq": 5672, "redis": 6379, "qdrant": 6333}
                        if include_qdrant else {"rabbitmq": 5672, "redis": 6379}
                    ).items()
                ],
            },
        },
        "Run one dependency task on the block-backed ECS host.",
        DependsOn=["DataVolumeAttachment", *(f"{name}Ingress" for name in ingress_ports)],
    )
    return {
        "AWSTemplateFormatVersion": "2010-09-09",
        "Description": "Private block-backed RabbitMQ, Redis and Qdrant for staging.",
        "Metadata": {"AWSToolsMetrics": {"AWSAgentToolkit": "aws-cloudformation@3"}},
        "Parameters": {
            "ClusterName": {"Type": "String", "Default": "ai-study-roadmap-staging"},
            "NamespaceArn": {"Type": "String"},
            "VpcId": {"Type": "AWS::EC2::VPC::Id"},
            "DataSubnetId": {"Type": "AWS::EC2::Subnet::Id"},
            "DataAvailabilityZone": {"Type": "AWS::EC2::AvailabilityZone::Name"},
            "WorkloadSecurityGroupId": {"Type": "AWS::EC2::SecurityGroup::Id"},
            "RabbitPasswordArn": {"Type": "String"},
            "ExistingDataVolumeId": {"Type": "String", "Default": "", "AllowedPattern": "vol-[a-f0-9]+|^$"},
            "InstanceType": {"Type": "String", "Default": "c7i-flex.large"},
            "EcsOptimizedAmi": {
                "Type": "AWS::SSM::Parameter::Value<AWS::EC2::Image::Id>",
                "Default": "/aws/service/ecs/optimized-ami/amazon-linux-2023/recommended/image_id",
            },
        },
        "Conditions": {"CreateDataVolume": {"Fn::Equals": [ref("ExistingDataVolumeId"), ""]}},
        "Resources": resources,
    }


if __name__ == "__main__":
    print(json.dumps(dependencies_template(), separators=(",", ":")))
