# MAINTAINER Tuan Nguyen <tuanan@hdbankamc.com.vn>

FROM odoo:19.0

COPY --chown=odoo:odoo ./setup /etc/odoo

COPY --chown=odoo:odoo ./customaddons /mnt/extra-addons

USER root

RUN chmod -R 555 /etc/odoo && \
    chmod -R 555 /mnt/extra-addons

# 1. System Dependencies with APT Caching
RUN --mount=type=cache,target=/var/cache/apt,sharing=locked \
    --mount=type=cache,target=/var/lib/apt/lists,sharing=locked \
    apt-get update && \
    apt-get -y install --no-install-recommends python3-pandas

# 2. Python Dependencies with PIP Caching
COPY additional_requirements.txt ./additional_requirements.txt

RUN --mount=type=cache,target=/root/.cache/pip,sharing=locked \
    pip3 install \
    -r ./additional_requirements.txt \
    --break-system-packages

USER odoo
