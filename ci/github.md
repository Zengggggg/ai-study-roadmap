# GitHub Actions và ECS

[CI](../.github/workflows/ci.yml) kiểm thử API, service và script phát hành, rồi
build frontend khi có push hoặc pull request. [Deploy ECS](../.github/workflows/deploy-ecs.yml)
chạy theo yêu cầu trên nhánh mặc định được bảo vệ. Workflow dùng chung [script
phát hành](ecs_release.py), các ECS service và quy trình migration trong
[hướng dẫn hạ tầng](README.md#1-dựng-staging-trên-aws).

Tạo các stack theo cấu hình của môi trường.

- [ECR](../infrastructure/aws/container-registry.yaml) tạo repository private cho
  từng image. Dùng output `EcrRegistry` và `EcrRepositoryPrefix` để điền biến GitHub.
- [IAM](../infrastructure/aws/github-actions-iam.yaml) tạo role build và tùy chọn
  role staging khi truyền danh sách ARN của ECS execution role và task role.
- [Mạng và ECS](../infrastructure/aws/staging-foundation.yaml) tạo subnet private
  và cluster trong VPC của RDS có sẵn. Gắn thêm security group từ output
  `DatabaseSecurityGroupId` vào RDS, đồng thời giữ các group đang được sử dụng.
  Đặt tiền tố họ task definition theo tên cluster, ví dụ
  `ai-study-roadmap-staging-booking-api`.
- [HTTPS staging](../infrastructure/aws/staging-edge.yaml) tạo CloudFront và
  ALB nội bộ. Dùng `StagingBaseUrl` cho `ECS_SMOKE_BASE_URL` và gắn target group
  từ `GatewayTargetGroupArn` vào ECS service `gateway`.
- [Database staging](../infrastructure/aws/staging-databases.yaml) dùng RDS
  private để tạo database riêng cho từng service. Chạy tác vụ
  `BootstrapTaskDefinitionArn` một lần trong private subnet trước khi rollout.
- `python ci/staging_workloads.py` xuất mẫu ECS service và bucket S3 private.
  `python ci/staging_dependencies.py` xuất mẫu RabbitMQ, Redis và Qdrant chạy
  trên một ECS container instance private, dùng EBS cho dữ liệu RabbitMQ và
  Qdrant. Các ECS app service chạy trên Fargate.

Tạo stack workload với `InitialDesiredCount=0`. Lấy ARN của các resource
`Connectionidentity`, `Connectionconversation`, `Connectionagent`,
`Connectionticket`, `Connectionbooking` và `Connectionknowledge` từ stack
database để điền các tham số `*DbSecretArn` tương ứng.
Dùng các output
`NamespaceArn` và `RabbitPasswordArn` cho stack dependency. Cập nhật stack
IAM với `ExecutionRoleArn` và `KnowledgeRoleArn` để nhận `StagingRoleArn`.
Bật workflow rollout sau khi tác vụ bootstrap và service dependency đã chạy.

## Kết nối GitHub Actions với AWS

1. Bảo vệ nhánh mặc định của repo. Trong **Settings → Environments**, tạo
   `build`, `staging` và `production`, giới hạn nhánh được deploy. Đặt
   **Required reviewers** cho `production` trước khi bật job production.
2. Tạo IAM OIDC provider cho `https://token.actions.githubusercontent.com` với
   audience `sts.amazonaws.com`. Tạo role riêng cho mỗi environment. Dùng
   `sts:AssumeRoleWithWebIdentity` và giới hạn các claim `aud` và `sub`.
   Repo `Zengggggg/ai-study-roadmap` tạo sau ngày 15/07/2026 nên `sub` mặc định
   có cả ID chủ sở hữu và ID repo. Dùng
   `repo:Zengggggg@145956611/ai-study-roadmap@1481620157:environment:staging`
   cho role staging và thay hậu tố bằng `build` hoặc `production` cho role tương ứng.
   [GitHub OIDC cho AWS](https://docs.github.com/en/actions/how-tos/secure-your-work/security-harden-deployments/oidc-in-aws)
3. Trong **Settings → Secrets and variables → Actions**, khai báo các biến
   bên dưới. Role OIDC cung cấp thông tin xác thực tạm thời cho job. Dùng
   GitHub-hosted runner cho CI và workflow deploy. Origin HTTPS của ứng dụng
   cần truy cập được từ runner để smoke test.

| Biến | Nơi đặt |
| --- | --- |
| `AWS_REGION`, `ECR_REGISTRY`, `ECR_REPOSITORY_PREFIX` | Repository variables, dùng chung cho build, staging và production |
| `AWS_ROLE_ARN` | Environment variable riêng cho từng role build, staging và production |
| `ECS_CLUSTER`, `ECS_SMOKE_BASE_URL` | Environment variables riêng của staging và production |
| `ECS_START_ZERO_SERVICES` | Đặt `true` ở environment đang bootstrap lần đầu với desired count 0 |
| `GOOGLE_OAUTH_SECRET_ARN` | Biến environment của staging khi dùng Google OAuth. Giá trị là ARN Secrets Manager của môi trường đó |
| `ECS_BUILD_ENABLED` | Repository variable. Đặt `true` để cho phép chạy `build_only` khi ECR và IAM role build đã sẵn sàng |
| `ECS_PIPELINE_ENABLED` | Repository variable. Bật `true` khi đã chuẩn bị ECR, ECS và dữ liệu staging |
| `ECS_PRODUCTION_ENABLED` | Repository variable. Bật `true` sau khi hạ tầng production và required reviewers sẵn sàng |

## Google OAuth trên staging

Thêm URI dưới đây vào **Authorized redirect URIs** của OAuth client loại **Web
application** trong Google Auth Platform.

```text
https://d3t6a2mszd12ji.cloudfront.net/api/v1/auth/google/callback
```

Tạo một JSON secret trong Secrets Manager cùng Region với ECS. Dùng ba khóa
`GOOGLE_OAUTH_CLIENT_ID`, `GOOGLE_OAUTH_CLIENT_SECRET` và
`GOOGLE_TOKEN_ENCRYPTION_KEY`. Khóa mã hóa token là khóa Fernet gồm 32 byte
ngẫu nhiên được mã hóa bằng URL-safe Base64. Tạo khóa một lần cho staging,
rồi lưu và giữ lại khóa đó khi cập nhật OAuth client.

Triển khai mẫu [quyền đọc secret cho ECS](../infrastructure/aws/staging-google-oauth.yaml)
với tên execution role của Identity và ARN của secret. Đặt `GOOGLE_OAUTH_SECRET_ARN`
trong environment `staging` của GitHub Actions, rồi chạy **Deploy ECS** cho staging.
Workflow gắn secret vào Identity và kiểm tra cờ `google_configured` trên
`/api/v1/auth/me`. Kiểm tra luồng đăng nhập bằng một tài khoản có quyền dùng
OAuth client trong Google Auth Platform.

## Phát hành

Trong **Actions → Deploy ECS → Run workflow**, chọn nhánh mặc định. Lần đầu để
`promote` tắt để chạy staging. Chọn `build_only` để chạy CI, build, quét và đẩy
image lên ECR trong khi chuẩn bị hạ tầng staging. Khi sẵn sàng rollout, bỏ chọn
`build_only`. Workflow chạy CI, build và quét image, rồi triển
khai staging bằng digest đã xác nhận. Kiểm tra Booking, SSE và các luồng có
worker trên staging. Khi phát hành production, chọn `promote`. Job production
chờ staging thành công và tuân theo quy tắc duyệt của environment.

Hai môi trường dùng chung registry và release manifest chứa digest. Nếu cần
rollback, tải artifact `previous-task-definitions-staging` hoặc
`previous-task-definitions-production` từ đúng workflow run. Làm theo hướng
dẫn [rollback ECS](README.md#rollback).

## Production trên AWS Singapore

1. Tạo VPC bằng [production-network.yaml](../infrastructure/aws/production-network.yaml).
   Dùng hai subnet private từ [staging-foundation.yaml](../infrastructure/aws/staging-foundation.yaml)
   với tên stack `ai-study-roadmap-production`. Tạo ALB private và URL HTTPS bằng
   [staging-edge.yaml](../infrastructure/aws/staging-edge.yaml) trong VPC này.
2. Tạo RDS bằng [production-postgres.yaml](../infrastructure/aws/production-postgres.yaml).
   Dùng output endpoint và ARN secret quản trị để triển khai
   [staging-databases.yaml](../infrastructure/aws/staging-databases.yaml)
   với `DatabaseNamePrefix=roadmap_production`. Chạy task bootstrap một lần
   trong các subnet private production với security group của ứng dụng.
3. Tạo secret riêng bằng [production-providers.yaml](../infrastructure/aws/production-providers.yaml).
   Trên Qdrant Cloud, chuẩn bị collection `fpt_policies_prod` có cùng kích thước
   embedding như Knowledge Service và chỉ mục `keyword` trên `tenant_id`.
   Lưu Database API key cho collection vào secret production.
4. Render workload bằng `python ci/staging_workloads.py`. Dùng
   `AppEnvironment=production`, `InitialDesiredCount=0`,
   `QdrantCollection=fpt_policies_prod`, URL Qdrant Cloud và ARN hai secret provider
   trong tham số workload. Dùng các ARN database production theo từng service.
   Render dependency với `dependencies_template("production", include_qdrant=False)`
   để khởi chạy RabbitMQ và Redis trên subnet private của production.
5. Tạo [role OIDC production](../infrastructure/aws/production-github-role.yaml)
   với ARN ECS execution role và Knowledge task role từ stack workload. Trong
   GitHub environment `production`, đặt `AWS_ROLE_ARN`, `ECS_CLUSTER`,
   `ECS_SMOKE_BASE_URL` và `ECS_START_ZERO_SERVICES=true` cho lần chạy đầu.
   Nếu bật Google OAuth, đăng ký callback theo URL production rồi đặt
   `GOOGLE_OAUTH_SECRET_ARN` sau khi lưu các giá trị OAuth.
6. Sau khi bootstrap RDS và dependency đã chạy, đặt `ECS_PRODUCTION_ENABLED=true`
   ở repository và chạy **Deploy ECS** trên `main` với `promote=true`.
   Duyệt job production sau khi staging thành công. Kiểm thử bằng tài khoản production
   riêng và nạp tài liệu đã được duyệt vào tenant production cần sử dụng.
