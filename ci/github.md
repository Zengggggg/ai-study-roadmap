# GitHub Actions và ECS

[CI](../.github/workflows/ci.yml) kiểm thử API, service và script phát hành, rồi
build frontend khi có push hoặc pull request. [Deploy ECS](../.github/workflows/deploy-ecs.yml)
chạy theo yêu cầu trên nhánh mặc định được bảo vệ. Workflow dùng chung [script
phát hành](ecs_release.py), các ECS service và quy trình migration trong
[hướng dẫn hạ tầng](README.md#1-dựng-staging-trên-aws).

Mẫu [CloudFormation staging](../infrastructure/aws/staging-foundation.yaml)
khai báo VPC, RDS PostgreSQL 17 private, ECR và ECS cluster. Các database của
ứng dụng, ECS service, broker, cache, object storage và HTTPS endpoint được
chuẩn bị theo bảng hạ tầng trước khi bật workflow. Dùng các output
`EcrRegistry`, `EcrRepositoryPrefix` và `EcsCluster` để điền biến GitHub.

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
| `ECS_PIPELINE_ENABLED` | Repository variable. Bật `true` khi đã chuẩn bị ECR, ECS và dữ liệu staging |
| `ECS_PRODUCTION_ENABLED` | Repository variable. Bật `true` sau khi hạ tầng production và required reviewers sẵn sàng |

## Phát hành

Trong **Actions → Deploy ECS → Run workflow**, chọn nhánh mặc định. Lần đầu để
`promote` tắt để chạy staging. Workflow chạy CI, build và quét image, rồi triển
khai staging bằng digest đã xác nhận. Kiểm tra Booking, SSE và các luồng có
worker trên staging. Khi phát hành production, chọn `promote`. Job production
chờ staging thành công và tuân theo quy tắc duyệt của environment.

Hai môi trường dùng chung registry và release manifest chứa digest. Nếu cần
rollback, tải artifact `previous-task-definitions-staging` hoặc
`previous-task-definitions-production` từ đúng workflow run. Làm theo hướng
dẫn [rollback ECS](README.md#rollback).
