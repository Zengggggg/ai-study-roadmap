# Triển khai ECS bằng GitLab CI/CD

Pipeline trong [`.gitlab-ci.yml`](../.gitlab-ci.yml) chạy test backend, test kiến
trúc, test logic deploy và build frontend cho merge request và các nhánh. Khi
bật deploy trên nhánh mặc định được bảo vệ, pipeline build 9 image, quét lỗ hổng
mức Critical bằng Trivy, đẩy ECR với tag commit SHA rồi triển khai staging. Job
production chờ staging đạt và người được phép bấm chạy. Hai môi trường dùng
cùng file `release-images.json` chứa image digest đã quét.

## 1. Dựng staging trên AWS

Dùng CloudFormation hoặc CDK để tạo tài nguyên nền. Pipeline này triển khai
image lên ECS service đã được tạo. Chuẩn bị các nhóm tài nguyên sau.

| Tài nguyên | Cấu hình ban đầu |
| --- | --- |
| VPC và ALB | Dùng ít nhất hai AZ. Đặt ECS tasks, PostgreSQL và RabbitMQ trong subnet private. Mở HTTPS tới ALB và đặt target group kiểu IP trỏ tới `gateway` cổng `8080`, path `/health/live`. Runner deploy cần tới được origin HTTPS để smoke test. |
| PostgreSQL | Tạo RDS staging và sáu database riêng cho Identity, Conversation, Agent, Ticket, Booking, Knowledge. Đặt quyền kết nối và quyền chạy migration cho mỗi database. Với schema cũ, diễn tập và đánh dấu baseline thủ công trước khi bật pipeline. [Quy trình database](../services/README.md#database-đã-có-dữ-liệu-từ-bản-dùng-create_all) |
| Broker, cache và Knowledge | Provision RabbitMQ topology từ [definitions.json](../infrastructure/rabbitmq/definitions.json). Đặt Redis, Qdrant và object storage theo các biến cấu hình trong [Compose](../compose.yaml). Bản hiện tại dùng adapter MinIO cho object storage. |
| ECR | Tạo 9 repository private với tag **immutable**, dùng chung cho staging và production trong cùng AWS account và region. Danh sách image dưới đây là suffix của `ECR_REPOSITORY_PREFIX`. |
| ECS Fargate | Tạo cluster staging, task definition và ECS service cho từng workload bên dưới. Dùng Linux/x86_64, `awsvpc`, một app container trong mỗi task definition và ECS rolling update có circuit breaker và rollback. Tạo log groups CloudWatch trước và cấp đúng execution role cho các task. |

### Task definitions và Service Connect

| Image ECR suffix | ECS services |
| --- | --- |
| `identity-service` | `identity-api` |
| `conversation-service` | `conversation-api`, `conversation-event-worker`, `conversation-outbox` |
| `agent-service` | `agent-api`, `agent-worker`, `agent-outbox` |
| `ticket-service` | `ticket-api`, `ticket-worker`, `ticket-outbox` |
| `booking-service` | `booking-api`, `booking-worker`, `booking-outbox` |
| `knowledge-service` | `knowledge-api`, `knowledge-worker`, `knowledge-outbox` |
| `api-gateway` | `api-gateway` |
| `frontend` | `frontend` |
| `gateway` | `gateway` |

Đặt command, biến môi trường và secret references theo từng workload trong
[`compose.yaml`](../compose.yaml). API dùng command mặc định trong image.
Consumer dùng `python -m app.worker`, publisher dùng
`python -m app.infrastructure.messaging.outbox`. Khai báo health check trong
ECS task definition cho các HTTP container. Đặt `APP_ENV=staging` hoặc
`APP_ENV=production` và dùng Secrets Manager references cho `DATABASE_URL` và
các secret khác. ECS execution role đọc secret theo ARN. GitLab role dùng để
triển khai và chuyển đúng task role cho ECS.

Đăng ký sáu domain API trong Service Connect với alias theo tên image
`<service>-service` ở cổng `8000`. Nginx cần alias `api-gateway:8000` và
`frontend:8080` trong cùng namespace. Thiết lập các URL nội bộ của API Gateway,
Agent và Booking theo các alias này. Worker nào gọi API cũng cần Service Connect
client mode. Mở các security group theo đúng luồng giữa task, ALB và dữ liệu.

Để bootstrap lần đầu, có thể tạo ECS service với desired count `0` và task
definition tham chiếu repository tương ứng. Chỉ gán
`ECS_START_ZERO_SERVICES=true` cho môi trường đang bootstrap. Lần deploy đầu sẽ
bật mỗi service đang ở 0 với desired count `1` sau khi migration thành công. Sau
khi stack đã chạy, bỏ biến này. Đặt số replica và autoscaling theo từng ECS service.

## 2. Cấu hình GitLab Runner và AWS auth

- Các job test dùng Linux runner với Docker executor. Runner cần truy cập
  registry, PyPI và npm để tải dependency.
- Các job AWS dùng Linux runner với **shell executor**, có Bash, Python 3.12 và
  AWS CLI v2. Runner build cần thêm Docker BuildKit và Trivy. Đăng ký protected
  runners cho riêng repo và tắt **Run untagged jobs** trên các runner này. Các cặp
  tag là `aws-deploy, aws-build`, `aws-deploy, aws-staging` và
  `aws-deploy, aws-production`.
- Với GitLab có OIDC discovery và JWKS truy cập được từ AWS, tạo IAM OIDC provider
  theo **issuer HTTPS của GitLab web**, audience `sts.amazonaws.com`. Tạo role
  cho từng môi trường. Trust policy dùng `sts:AssumeRoleWithWebIdentity`,
  `<issuer-host>:aud = sts.amazonaws.com` và
  `<issuer-host>:sub = project_path:<group/project>:ref_type:branch:ref:master`.
  Điền đầy đủ project path và nhánh mặc định thực tế. [GitLab OIDC cho AWS](https://docs.gitlab.com/ci/cloud_services/aws/)
- Với GitLab private dùng runner EC2 có instance profile hợp lệ, đặt
  `AWS_AUTH_MODE=instance-profile`. Đăng ký runner có từng vai trò trên instance
  riêng và chỉ gán cặp tag phù hợp để đúng job dùng đúng role.

Role build cần `ecr:GetAuthorizationToken`, `ecr:ListImages` và các thao tác
push/pull trên 9 repository. Role deploy cần quyền mô tả ECS service,
task và task definition, đọc và gắn tag task definition, đăng ký task definition,
chạy migration task và cập nhật service trong cluster đích. Giới hạn
`iam:PassRole` theo đúng ARN execution role và task role với
`iam:PassedToService = ecs-tasks.amazonaws.com`. Xác nhận execution role của
Fargate có quyền pull image, gửi log và đọc các secret references của task.
[AWS ECS IAM actions](https://docs.aws.amazon.com/service-authorization/latest/reference/list_amazonelasticcontainerservice.html) ·
[AWS PassRole](https://docs.aws.amazon.com/IAM/latest/UserGuide/id_roles_use_passrole.html)

## 3. Khai báo biến và chạy lần đầu

Trong GitLab, bảo vệ nhánh `master`, tạo các environment `build`, `staging` và
`production`. Khai báo các biến dưới đây trong **Settings → CI/CD → Variables**.
Các biến riêng của từng môi trường dùng environment scope tương ứng.

| Biến | Environment scope và ví dụ |
| --- | --- |
| `AWS_REGION` | Cả ba môi trường, ví dụ `ap-southeast-1` |
| `ECR_REGISTRY` | Cùng giá trị cho cả ba, dạng `123456789012.dkr.ecr.ap-southeast-1.amazonaws.com` |
| `ECR_REPOSITORY_PREFIX` | Cùng giá trị cho cả ba, ví dụ `chatbot` |
| `AWS_ROLE_ARN` | ARN role riêng cho mỗi môi trường nếu dùng OIDC |
| `AWS_AUTH_MODE` | Mặc định `oidc`, hoặc `instance-profile` cho runner EC2 tương ứng |
| `ECS_CLUSTER` | Staging và production có giá trị riêng, ví dụ `chatbot-staging` và `chatbot-production` |
| `ECS_SMOKE_BASE_URL` | HTTPS origin của staging hoặc production, ví dụ `https://staging.example.com` |
| `ECS_START_ZERO_SERVICES` | `true` trong lần bootstrap với desired count 0 |
| `ECS_PIPELINE_ENABLED` | Biến project có scope `*`. Đặt `true` khi ECR, ECS, runner và database staging đã sẵn sàng |
| `ECS_PRODUCTION_ENABLED` | Biến project có scope `*`. Đặt `true` khi đã chuẩn bị AWS production và quyền chạy job production |

1. Đẩy thay đổi qua merge request để kiểm tra CI. Sau khi staging sẵn sàng, bật
   `ECS_PIPELINE_ENABLED` và chạy pipeline trên nhánh mặc định được bảo vệ.
2. Job staging chạy cả sáu Alembic migrations và migration checkpoint của Agent
   bằng ECS one-off tasks. Các task dùng cùng image mới, networking và credential
   database của API. Pipeline kiểm tra exit code rồi mới cập nhật service theo
   thứ tự API, consumer, outbox, frontend/API Gateway và Nginx.
3. Kiểm tra job staging qua revision ECS thực tế và các endpoint `/`,
   `/health/live`, `/api/v1/auth/me`. Chạy thêm luồng nghiệp vụ Booking, SSE,
   ticket và Knowledge trên staging như checklist phát hành.
4. Bảo vệ production environment và giới hạn người được phép chạy. Bật chặn
   deployment cũ trong GitLab. Sau khi staging đạt và đã quyết định phát hành,
   bấm job **deploy-production** trong cùng pipeline.
   [GitLab deployment safety](https://docs.gitlab.com/ci/environments/deployment_safety/)

## Rollback

Mỗi job deploy lưu artifact `previous-task-definitions.json` với revision và
desired count trước khi rollout. Khi cần hoàn tác service và schema còn tương
thích, dùng revision trong artifact của đúng môi trường rồi xác minh rollout.

~~~bash
aws ecs update-service --cluster chatbot-staging --service booking-api \
  --task-definition '<ARN revision trước>'
aws ecs wait services-stable --cluster chatbot-staging --services booking-api
~~~

Nếu hoàn tác lần bootstrap, khôi phục cả desired count trước đó. Khi migration
đã mở rộng schema, giữ schema tương thích qua các phiên bản ứng dụng khi rollback.
Nếu cần phục hồi dữ liệu, dùng quy trình backup/restore đã diễn tập. Các revision
baseline Alembic sẽ xóa bảng nghiệp vụ nếu chạy downgrade về base.
