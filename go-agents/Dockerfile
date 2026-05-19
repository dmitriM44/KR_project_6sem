# file: go-agents/Dockerfile
FROM golang:1.26-alpine AS builder
WORKDIR /src
COPY go.mod go.sum* ./
RUN go mod download
COPY . .
RUN CGO_ENABLED=0 go build -o /agent .

FROM alpine:latest
WORKDIR /app
COPY --from=builder /agent .
EXPOSE 8080
CMD ["./agent"]