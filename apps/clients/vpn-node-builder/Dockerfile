# vpn-node-builder CLI image (ghcr.io/novassist-ai/vpn-node-builder)
#
# Build from repository root:
#   docker build -f apps/clients/vpn-node-builder/Dockerfile \
#     --build-arg env=dev \
#     --build-arg version=dev \
#     --build-arg bastion_image_name=mycs-node-image_dev \
#     --build-arg bastion_image_owner=244289018343 \
#     --build-arg bastion_image_bucket_prefix=mycsimages \
#     --build-arg bastion_image_storage_account_prefix=mycs \
#     --build-arg bastion_image_container=nodeimage \
#     -t ghcr.io/novassist-ai/vpn-node-builder:dev .

FROM python:3.12-slim-bookworm

ARG env=dev
ARG version=dev
ARG bastion_image_name=mycs-node-image_dev
# Publisher locators (cloud-specific; dev vs prod accounts may differ).
ARG bastion_image_owner=244289018343
ARG bastion_image_bucket_prefix=mycsimages
ARG bastion_image_storage_account_prefix=mycs
ARG bastion_image_container=nodeimage

ENV env=${env}
ENV version=${version}
ENV TF_VAR_bastion_image_name=${bastion_image_name}
ENV TF_VAR_bastion_image_owner=${bastion_image_owner}
ENV TF_VAR_bastion_image_bucket_prefix=${bastion_image_bucket_prefix}
ENV TF_VAR_bastion_image_storage_account_prefix=${bastion_image_storage_account_prefix}
ENV TF_VAR_bastion_image_container=${bastion_image_container}
# Docker sets TERM=xterm, which gives the dashboard only 16 colors.
ENV TERM=xterm-256color
ENV VPNB_COOKBOOK_PATH=/usr/local/lib/vpn-node-builder/cloud/cookbook
ENV PATH="/usr/local/lib/vpn-node-builder/.build/bin:${PATH}"

RUN apt-get update && apt-get install -y --no-install-recommends \
    bash ca-certificates curl git jq openssh-client sshpass unzip zip \
    build-essential autoconf automake libtool pkg-config \
    iptables libqrencode4 \
    && rm -rf /var/lib/apt/lists/*

# Go — build cookbook helper binaries into the image
RUN ARCH="$(dpkg --print-architecture)" \
    && curl -fsSL "https://go.dev/dl/go1.22.5.linux-${ARCH}.tar.gz" \
    | tar -C /usr/local -xz
ENV PATH="/usr/local/go/bin:${PATH}"

COPY libs/shared/app/golang /build/libs/shared/app/golang
COPY apps/clients/vpn-node-builder/scripts/build-utils.sh /build/apps/clients/vpn-node-builder/scripts/build-utils.sh
WORKDIR /build
RUN bash apps/clients/vpn-node-builder/scripts/build-utils.sh :dev:clean-all: \
    && mkdir -p /usr/local/lib/vpn-node-builder/.build \
    && cp -a .build/bin /usr/local/lib/vpn-node-builder/.build/

# The recipes use relative module paths. Keep cookbook and modules together.
COPY cloud/cookbook /usr/local/lib/vpn-node-builder/cloud/cookbook
COPY cloud/modules /usr/local/lib/vpn-node-builder/cloud/modules
# Terraform and provider versions come from cloud/cookbook/versions.json.
# This argument replaces versions for a test, for example "aws=6.60.0 tls=4.4.0".
ARG terraform_versions=""
COPY apps/clients/vpn-node-builder/scripts/prepare-image.sh \
    apps/clients/vpn-node-builder/scripts/apply_terraform_versions.py /tmp/
RUN chmod +x /tmp/prepare-image.sh \
    && TERRAFORM_VERSIONS="${terraform_versions}" /tmp/prepare-image.sh \
    && rm -f /tmp/prepare-image.sh /tmp/apply_terraform_versions.py

# Do this last. Then a change of the CLI does not repeat the downloads above.
COPY apps/clients/vpn-node-builder /tmp/vpn-node-builder
RUN pip install --no-cache-dir /tmp/vpn-node-builder \
    && rm -rf /tmp/vpn-node-builder

WORKDIR /work
ENTRYPOINT ["vpnb"]
