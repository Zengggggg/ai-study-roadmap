# Source this file from the GitLab job shell.
set -euo pipefail
set +x

: "${AWS_REGION:?Set AWS_REGION for this GitLab environment}"
export AWS_DEFAULT_REGION="$AWS_REGION"
export AWS_CONFIG_FILE=/dev/null AWS_SHARED_CREDENTIALS_FILE=/dev/null AWS_PAGER=""
unset AWS_ACCESS_KEY_ID AWS_SECRET_ACCESS_KEY AWS_SESSION_TOKEN AWS_SECURITY_TOKEN
unset AWS_PROFILE AWS_DEFAULT_PROFILE AWS_WEB_IDENTITY_TOKEN_FILE

case "${AWS_AUTH_MODE:-oidc}" in
  oidc)
    : "${AWS_ROLE_ARN:?Set AWS_ROLE_ARN for this GitLab environment}"
    : "${AWS_OIDC_TOKEN:?GitLab OIDC did not supply a job token}"
    aws_oidc_file=$(mktemp)
    trap 'rm -f -- "$aws_oidc_file"' EXIT
    printf '%s' "$AWS_OIDC_TOKEN" > "$aws_oidc_file"
    export AWS_ROLE_ARN AWS_WEB_IDENTITY_TOKEN_FILE="$aws_oidc_file"
    export AWS_ROLE_SESSION_NAME="gitlab-${CI_PROJECT_ID}-${CI_JOB_ID}"
    export AWS_EC2_METADATA_DISABLED=true
    ;;
  instance-profile)
    unset AWS_ROLE_ARN AWS_ROLE_SESSION_NAME
    export AWS_EC2_METADATA_DISABLED=false
    ;;
  *)
    echo 'AWS_AUTH_MODE must be oidc or instance-profile' >&2
    exit 1
    ;;
esac
unset AWS_OIDC_TOKEN

aws_identity=$(aws sts get-caller-identity --query Arn --output text)
case "$aws_identity" in
  arn:aws:sts::*:assumed-role/*) ;;
  *) echo 'Deploy jobs require an assumed IAM role' >&2; exit 1 ;;
esac
