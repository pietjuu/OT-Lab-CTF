# Blauwater PLC - authentic OpenPLC runtime mode.
#
# Builds on the OpenPLC v3 runtime image (built once from the upstream repo -
# see plc/openplc/README.md for the one-time `docker build -t openplc:v3`),
# adds the Blauwater control program, and auto-loads + auto-runs it headlessly.
#
# NOTE: OpenPLC v3 is end-of-life (superseded by OpenPLC Runtime v4). It is
# offered here as the "real vendor PLC" option; the default PLC_MODE=soft uses
# the lightweight, fully-tested Python soft-PLC which is kinder to a 10 GB Pi.
ARG OPENPLC_BASE=openplc:v3
FROM ${OPENPLC_BASE}

COPY plc/openplc/program/plant.st /workdir/webserver/st_files_default/plant.st
COPY plc/openplc/entrypoint.sh    /usr/local/bin/openplc-entrypoint.sh
RUN chmod +x /usr/local/bin/openplc-entrypoint.sh

EXPOSE 502 8080
ENTRYPOINT ["/usr/local/bin/openplc-entrypoint.sh"]
