FROM harbor.iaas.refresquito.io/common/node:24-debian13-dev
RUN apt-get update && apt-get install -y --no-install-recommends openssh-server git && mkdir -p /run/sshd && useradd -m -s /bin/bash git && passwd -d git && ssh-keygen -A
