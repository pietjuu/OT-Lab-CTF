# Blauwater engineering jumpbox - the pivot box between IT and OT.
# Ships with the tools a learner needs: nmap, tcpdump, mosquitto clients,
# python3 + pymodbus. SSH password auth is ON with intentionally weak creds.
FROM debian:12-slim

ENV DEBIAN_FRONTEND=noninteractive

RUN apt-get update && apt-get install -y --no-install-recommends \
      openssh-server nmap tcpdump mosquitto-clients \
      python3 python3-pip iproute2 iputils-ping net-tools dnsutils \
      curl less vim-tiny ca-certificates procps libcap2-bin \
    && rm -rf /var/lib/apt/lists/*

# pymodbus (same pin as the rest of the lab) + scapy for the capture generator.
RUN pip3 install --no-cache-dir --break-system-packages \
      pymodbus==3.6.9 scapy==2.5.0

# Allow the non-root engineer to run tcpdump (capture the OT maintenance traffic).
RUN mkdir -p /run/sshd /opt/seed \
    && ssh-keygen -A \
    && setcap cap_net_raw,cap_net_admin+eip "$(command -v tcpdump)"

COPY jumpbox/entrypoint.sh /usr/local/bin/entrypoint.sh
COPY jumpbox/make_pcap.py  /opt/seed/make_pcap.py
COPY jumpbox/maint_agent.py /opt/seed/maint_agent.py
COPY plc/openplc/program/plant.st /opt/seed/plant.st

RUN chmod +x /usr/local/bin/entrypoint.sh \
    && sed -i \
      -e 's/#\?PasswordAuthentication.*/PasswordAuthentication yes/' \
      -e 's/#\?PermitRootLogin.*/PermitRootLogin no/' \
      -e 's/#\?UsePAM.*/UsePAM yes/' \
      /etc/ssh/sshd_config

EXPOSE 22
ENTRYPOINT ["/usr/local/bin/entrypoint.sh"]
