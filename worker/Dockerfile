FROM debian:trixie-slim

RUN apt-get update \
    && apt-get install -y --no-install-recommends g++ make libcurl4-openssl-dev ca-certificates \
    && rm -rf /var/lib/apt/lists/*

RUN useradd --create-home --uid 10003 --shell /usr/sbin/nologin workeruser

WORKDIR /src
COPY Makefile ./
COPY src ./src
RUN make && chmod 555 /src/robot

USER workeruser
CMD ["/src/robot"]
