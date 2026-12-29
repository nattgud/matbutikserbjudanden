FROM alpine:3.22
RUN apk add --no-cache chromium socat && adduser -D chromium
COPY run.sh /run.sh
RUN chmod +x /run.sh
CMD ["/run.sh"]
