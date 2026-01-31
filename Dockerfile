FROM alpine:latest AS builder

RUN apk add --no-cache git make build-base

RUN git clone https://github.com/rofl0r/microsocks.git /tmp/microsocks \
    && cd /tmp/microsocks \
    && make \
    && mv microsocks /usr/bin/microsocks

FROM alpine:latest

COPY --from=builder /usr/bin/microsocks /usr/bin/microsocks

RUN apk add --no-cache openvpn python3 bash

WORKDIR /app

ENTRYPOINT ["/bin/bash", "/app/entrypoint.sh"]
