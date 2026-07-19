# 部署架构实施方案

## 一、实施概述

基于Apex v5的设计需求，实现完整的部署架构，包括本地计算优化、AI模型部署、图像生成服务和云服务部署方案。

## 二、Docker容器化部署

### 2.1 核心容器设计

```yaml
# docker-compose.yml
version: '3.8'

services:
  # Web应用服务
  apex-web:
    build: 
      context: ./apex-web
      dockerfile: Dockerfile
    ports:
      - "8000:8000"
    environment:
      - DATABASE_URL=postgresql://apex:apex@postgres:5432/apex
      - REDIS_URL=redis://redis:6379
      - OLLAMA_URL=http://ollama:11434
    depends_on:
      - postgres
      - redis
      - ollama
    volumes:
      - ./uploads:/app/uploads
      - ./generated_images:/app/generated_images
    restart: unless-stopped
    healthcheck:
      test: ["CMD", "curl", "-f", "http://localhost:8000/health"]
      interval: 30s
      timeout: 10s
      retries: 3

  # PostgreSQL数据库
  postgres:
    image: postgres:15
    environment:
      POSTGRES_DB: apex
      POSTGRES_USER: apex
      POSTGRES_PASSWORD: apex
    volumes:
      - postgres_data:/var/lib/postgresql/data
      - ./init.sql:/docker-entrypoint-initdb.d/init.sql
    ports:
      - "5432:5432"
    restart: unless-stopped

  # Redis缓存
  redis:
    image: redis:7-alpine
    ports:
      - "6379:6379"
    volumes:
      - redis_data:/data
    restart: unless-stopped
    command: redis-server --appendonly yes

  # Ollama本地模型服务
  ollama:
    image: ollama/ollama
    ports:
      - "11434:11434"
    volumes:
      - ollama_data:/root/.ollama
    restart: unless-stopped
    environment:
      - OLLAMA_ORIGINS=http://localhost:8000
    healthcheck:
      test: ["CMD", "curl", "-f", "http://localhost:11434/api/tags"]
      interval: 30s
      timeout: 10s
      retries: 3

  # 图像生成服务
  apex-graphics:
    build:
      context: ./apex-graphics
      dockerfile: Dockerfile
    ports:
      - "8001:8001"
    environment:
      - OUTPUT_DIR=/app/generated_images
    volumes:
      - ./generated_images:/app/generated_images
    depends_on:
      - redis
    restart: unless-stopped
    healthcheck:
      test: ["CMD", "curl", "-f", "http://localhost:8001/health"]
      interval: 30s
      timeout: 10s
      retries: 3

  # Nginx反向代理
  nginx:
    image: nginx:alpine
    ports:
      - "80:80"
      - "443:443"
    volumes:
      - ./nginx.conf:/etc/nginx/nginx.conf
      - ./ssl:/etc/nginx/ssl
    depends_on:
      - apex-web
      - apex-graphics
    restart: unless-stopped

volumes:
  postgres_data:
  redis_data:
  ollama_data:
```

### 2.2 Dockerfile配置

```dockerfile
# apex-web/Dockerfile
FROM python:3.12-slim

WORKDIR /app

# 安装系统依赖
RUN apt-get update && apt-get install -y \
    gcc \
    g++ \
    && rm -rf /var/lib/apt/lists/*

# 安装Python依赖
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# 复制应用代码
COPY . .

# 创建非root用户
RUN useradd -m -u 1000 apex && chown -R apex:apex /app
USER apex

# 健康检查
HEALTHCHECK --interval=30s --timeout=10s --start-period=5s --retries=3 \
    CMD curl -f http://localhost:8000/health || exit 1

EXPOSE 8000
CMD ["uvicorn", "apex_web.server:app", "--host", "0.0.0.0", "--port", "8000"]
```

```dockerfile
# apex-graphics/Dockerfile
FROM python:3.12-slim

WORKDIR /app

# 安装系统依赖
RUN apt-get update && apt-get install -y \
    gcc \
    g++ \
    libpq-dev \
    && rm -rf /var/lib/apt/lists/*

# 安装Python依赖
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# 复制应用代码
COPY . .

# 创建非root用户
RUN useradd -m -u 1000 apex && chown -R apex:apex /app
USER apex

# 健康检查
HEALTHCHECK --interval=30s --timeout=10s --start-period=5s --retries=3 \
    CMD curl -f http://localhost:8001/health || exit 1

EXPOSE 8001
CMD ["uvicorn", "apex_graphics.server:app", "--host", "0.0.0.0", "--port", "8001"]
```

### 2.3 Nginx配置

```nginx
# nginx.conf
events {
    worker_connections 1024;
}

http {
    upstream apex_web {
        server apex-web:8000;
    }

    upstream apex_graphics {
        server apex-graphics:8001;
    }

    # HTTP重定向到HTTPS
    server {
        listen 80;
        server_name apex.local;
        return 301 https://$server_name$request_uri;
    }

    # HTTPS主服务器
    server {
        listen 443 ssl http2;
        server_name apex.local;

        # SSL证书配置
        ssl_certificate /etc/nginx/ssl/cert.pem;
        ssl_certificate_key /etc/nginx/ssl/key.pem;
        ssl_protocols TLSv1.2 TLSv1.3;
        ssl_ciphers HIGH:!aNULL:!MD5;

        # 主应用
        location / {
            proxy_pass http://apex_web;
            proxy_set_header Host $host;
            proxy_set_header X-Real-IP $remote_addr;
            proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
            proxy_set_header X-Forwarded-Proto $scheme;
            
            # 超时设置
            proxy_connect_timeout 60s;
            proxy_read_timeout 120s;
            proxy_send_timeout 120s;
        }

        # 图像生成服务
        location /images/ {
            proxy_pass http://apex_graphics;
            proxy_set_header Host $host;
            proxy_set_header X-Real-IP $remote_addr;
            proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
            proxy_set_header X-Forwarded-Proto $scheme;
            
            # 大文件上传支持
            proxy_request_buffering off;
            proxy_buffering off;
            client_max_body_size 100M;
        }

        # 静态文件
        location /static/ {
            alias /app/static/;
            expires 1y;
            add_header Cache-Control "public, immutable";
        }

        # 健康检查
        location /health {
            access_log off;
            return 200 "OK\n";
            add_header Content-Type text/plain;
        }

        # 日志配置
        access_log /var/log/nginx/access.log;
        error_log /var/log/nginx/error.log;
    }
}
```

## 三、Kubernetes部署方案

### 3.1 生产级K8s配置

```yaml
# k8s/namespace.yaml
apiVersion: v1
kind: Namespace
metadata:
  name: apex
  labels:
    app: apex
```

```yaml
# k8s/configmap.yaml
apiVersion: v1
kind: ConfigMap
metadata:
  name: apex-config
  namespace: apex
data:
  database-url: "postgresql://apex:apex@postgres:5432/apex"
  redis-url: "redis://redis:6379"
  ollama-url: "http://ollama:11434"
  log-level: "INFO"
  image-output-dir: "/app/generated_images"
```

```yaml
# k8s/secrets.yaml
apiVersion: v1
kind: Secret
metadata:
  name: apex-secrets
  namespace: apex
type: Opaque
data:
  database-password: YXBleA==  # apex (base64编码)
  redis-password: YXBleA==
  openai-api-key: <your-openai-api-key-base64>
```

```yaml
# k8s/web-deployment.yaml
apiVersion: apps/v1
kind: Deployment
metadata:
  name: apex-web
  namespace: apex
spec:
  replicas: 3
  selector:
    matchLabels:
      app: apex-web
  template:
    metadata:
      labels:
        app: apex-web
    spec:
      containers:
      - name: apex-web
        image: apex-web:latest
        ports:
        - containerPort: 8000
        env:
        - name: DATABASE_URL
          valueFrom:
            configMapKeyRef:
              name: apex-config
              key: database-url
        - name: REDIS_URL
          valueFrom:
            configMapKeyRef:
              name: apex-config
              key: redis-url
        - name: OLLAMA_URL
          valueFrom:
            configMapKeyRef:
              name: apex-config
              key: ollama-url
        - name: LOG_LEVEL
          valueFrom:
            configMapKeyRef:
              name: apex-config
              key: log-level
        resources:
          requests:
            memory: "512Mi"
            cpu: "250m"
          limits:
            memory: "1Gi"
            cpu: "500m"
        livenessProbe:
          httpGet:
            path: /health
            port: 8000
          initialDelaySeconds: 30
          periodSeconds: 10
        readinessProbe:
          httpGet:
            path: /health
            port: 8000
          initialDelaySeconds: 5
          periodSeconds: 5
      volumes:
      - name: uploads
        persistentVolumeClaim:
          claimName: apex-pvc
      - name: images
        persistentVolumeClaim:
          claimName: apex-pvc
```

```yaml
# k8s/graphics-deployment.yaml
apiVersion: apps/v1
kind: Deployment
metadata:
  name: apex-graphics
  namespace: apex
spec:
  replicas: 2
  selector:
    matchLabels:
      app: apex-graphics
  template:
    metadata:
      labels:
        app: apex-graphics
    spec:
      containers:
      - name: apex-graphics
        image: apex-graphics:latest
        ports:
        - containerPort: 8001
        env:
        - name: OUTPUT_DIR
          valueFrom:
            configMapKeyRef:
              name: apex-config
              key: image-output-dir
        - name: REDIS_URL
          valueFrom:
            configMapKeyRef:
              name: apex-config
              key: redis-url
        resources:
          requests:
            memory: "1Gi"
            cpu: "500m"
          limits:
            memory: "2Gi"
            cpu: "1000m"
        livenessProbe:
          httpGet:
            path: /health
            port: 8001
          initialDelaySeconds: 30
          periodSeconds: 10
      volumes:
      - name: images
        persistentVolumeClaim:
          claimName: apex-pvc
```

```yaml
# k8s/service.yaml
apiVersion: v1
kind: Service
metadata:
  name: apex-web-service
  namespace: apex
spec:
  selector:
    app: apex-web
  ports:
  - protocol: TCP
    port: 80
    targetPort: 8000
  type: ClusterIP
```

```yaml
# k8s/ingress.yaml
apiVersion: networking.k8s.io/v1
kind: Ingress
metadata:
  name: apex-ingress
  namespace: apex
  annotations:
    nginx.ingress.kubernetes.io/rewrite-target: /
    cert-manager.io/cluster-issuer: letsencrypt-prod
spec:
  tls:
  - hosts:
    - apex.example.com
    secretName: apex-tls
  rules:
  - host: apex.example.com
    http:
      paths:
      - path: /
        pathType: Prefix
        backend:
          service:
            name: apex-web-service
            port:
              number: 80
```

## 四、云服务部署方案

### 4.1 AWS部署架构

```yaml
# AWS架构图
┌─────────────────────────────────────────────────────────────┐
│                    AWS CloudFront                             │
│  (CDN + SSL)                                                │
└─────────────────────┬───────────────────────────────────────┘
                      │
┌─────────────────────┴───────────────────────────────────────┐
│                    AWS Application Load Balancer              │
│  (健康检查, SSL终止, 路由)                                   │
└─────────────────────┬───────────────────────────────────────┘
                      │
    ┌─────────────────┼─────────────────┐
    │                 │                 │
┌───┴─────────┐ ┌───┴─────────┐ ┌───┴─────────┐
│ EC2实例组1  │ │ EC2实例组2  │ │ EC2实例组3  │
│ (Web应用)   │ │ (Web应用)   │ │ (Web应用)   │
│ 4核8GB x3   │ │ 4核8GB x3   │ │ 4核8GB x3   │
└──────┬──────┘ └──────┬──────┘ └──────┬──────┘
       │               │               │
       └───────┬───────┼───────┬───────┘
               │       │       │
    ┌───────────┴───────┴───────┴───────────┐
    │          Amazon RDS PostgreSQL         │
    │           8核16GB, 多可用区            │
    └─────────────────┬─────────────────────┘
                      │
    ┌─────────────────┴─────────────────────┐
    │          Amazon ElastiCache Redis      │
    │              4核8GB 集群               │
    └─────────────────┬─────────────────────┘
                      │
    ┌─────────────────┴─────────────────────┐
    │        Amazon S3 存储                 │
    │   - 静态文件                          │
    │   - 用户上传                          │
    │   - 生成的图像                         │
    └─────────────────────────────────────────┘
```

### 4.2 Terraform基础设施代码

```hcl
# main.tf
provider "aws" {
  region = "us-east-1"
}

# VPC配置
resource "aws_vpc" "apex_vpc" {
  cidr_block = "10.0.0.0/16"
  enable_dns_support   = true
  enable_dns_hostnames = true
  
  tags = {
    Name = "apex-vpc"
  }
}

# 子网配置
resource "aws_subnet" "public_subnet" {
  vpc_id                  = aws_vpc.apex_vpc.id
  cidr_block              = "10.0.1.0/24"
  availability_zone       = "us-east-1a"
  map_public_ip_on_launch = true
  
  tags = {
    Name = "apex-public-subnet"
  }
}

# 安全组
resource "aws_security_group" "apex_sg" {
  name        = "apex-sg"
  description = "Apex application security group"
  vpc_id      = aws_vpc.apex_vpc.id

  ingress {
    from_port   = 80
    to_port     = 80
    protocol    = "tcp"
    cidr_blocks = ["0.0.0.0/0"]
  }

  ingress {
    from_port   = 443
    to_port     = 443
    protocol    = "tcp"
    cidr_blocks = ["0.0.0.0/0"]
  }

  egress {
    from_port   = 0
    to_port     = 0
    protocol    = "-1"
    cidr_blocks = ["0.0.0.0/0"]
  }

  tags = {
    Name = "apex-sg"
  }
}

# RDS配置
resource "aws_db_instance" "apex_db" {
  identifier              = "apex-db"
  engine                  = "postgres"
  engine_version          = "15"
  instance_class          = "db.t3.large"
  allocated_storage       = 100
  storage_type           = "gp2"
  username               = "apex"
  password               = var.db_password
  vpc_security_group_ids = [aws_security_group.apex_sg.id]
  db_subnet_group_name    = aws_db_subnet_group.apex_db.name
  multi_az               = true
  storage_encrypted      = true
  
  tags = {
    Name = "apex-db"
  }
}

# ElastiCache配置
resource "aws_elasticache_subnet_group" "apex_redis" {
  name       = "apex-redis"
  subnet_ids = [aws_subnet.public_subnet.id]
}

resource "aws_elasticache_replication_group" "apex_redis" {
  replication_group_id          = "apex-redis"
  replication_group_description = "Apex Redis cluster"
  node_type                     = "cache.m5.large"
  engine_version               = "7.x"
  num_cache_clusters           = 2
  port                         = 6379
  parameter_group_name        = "default.redis7"
  subnet_group_name           = aws_elasticache_subnet_group.apex_redis.name
  security_group_ids           = [aws_security_group.apex_sg.id]
  
  tags = {
    Name = "apex-redis"
  }
}

# S3存储桶
resource "aws_s3_bucket" "apex_storage" {
  bucket = "apex-storage-12345"
  
  tags = {
    Name = "apex-storage"
  }
}

# IAM角色
resource "aws_iam_role" "ecs_task_role" {
  name = "apex-ecs-task-role"
  
  assume_role_policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Action = "sts:AssumeRole"
      Effect = "Allow"
      Principal = {
        Service = "ecs-tasks.amazonaws.com"
      }
    }]
  })
}

resource "aws_iam_role_policy_attachment" "ecs_task_policy" {
  role       = aws_iam_role.ecs_task_role.name
  policy_arn = "arn:aws:iam::aws:policy/service-role/AmazonECSTaskExecutionRolePolicy"
}
```

## 五、部署脚本和自动化

### 5.1 部署自动化脚本

```bash
#!/bin/bash
# deploy.sh - 自动化部署脚本

set -e

# 配置
ENVIRONMENT=${1:-production}
PROJECT_ROOT="/opt/apex"
BACKUP_DIR="/opt/backups"

# 颜色输出
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
NC='\033[0m' # No Color

# 日志函数
log_info() {
    echo -e "${GREEN}[INFO]${NC} $1"
}

log_warn() {
    echo -e "${YELLOW}[WARN]${NC} $1"
}

log_error() {
    echo -e "${RED}[ERROR]${NC} $1"
}

# 检查前置条件
check_prerequisites() {
    log_info "检查前置条件..."
    
    # 检查Docker
    if ! command -v docker &> /dev/null; then
        log_error "Docker未安装"
        exit 1
    fi
    
    # 检查Docker Compose
    if ! command -v docker-compose &> /dev/null; then
        log_error "Docker Compose未安装"
        exit 1
    fi
    
    # 检查kubectl (K8s环境)
    if [ "$ENVIRONMENT" = "kubernetes" ] && ! command -v kubectl &> /dev/null; then
        log_error "kubectl未安装"
        exit 1
    fi
    
    log_info "前置条件检查完成"
}

# 备份现有数据
backup_data() {
    log_info "备份数据..."
    
    if [ -d "$PROJECT_ROOT" ]; then
        timestamp=$(date +%Y%m%d_%H%M%S)
        backup_path="$BACKUP_DIR/apex_backup_$timestamp"
        
        mkdir -p "$backup_path"
        cp -r "$PROJECT_ROOT"/* "$backup_path/"
        
        log_info "数据备份完成: $backup_path"
    fi
}

# 构建Docker镜像
build_docker_images() {
    log_info "构建Docker镜像..."
    
    cd "$PROJECT_ROOT"
    
    # 构建Web应用
    docker-compose build --no-cache apex-web
    
    # 构建图像生成服务
    docker-compose build --no-cache apex-graphics
    
    log_info "Docker镜像构建完成"
}

# 部署到Docker
deploy_docker() {
    log_info "部署到Docker环境..."
    
    cd "$PROJECT_ROOT"
    
    # 停止现有服务
    docker-compose down
    
    # 启动新服务
    docker-compose up -d
    
    # 检查服务状态
    sleep 10
    docker-compose ps
    
    log_info "Docker部署完成"
}

# 部署到Kubernetes
deploy_kubernetes() {
    log_info "部署到Kubernetes..."
    
    # 初始化K8s配置
    kubectl config use-context production
    
    # 应用配置
    kubectl apply -f k8s/namespace.yaml
    kubectl apply -f k8s/configmap.yaml
    kubectl apply -f k8s/secrets.yaml
    
    # 部署应用
    kubectl apply -f k8s/web-deployment.yaml
    kubectl apply -f k8s/graphics-deployment.yaml
    kubectl apply -f k8s/service.yaml
    kubectl apply -f k8s/ingress.yaml
    
    # 等待部署完成
    kubectl rollout status deployment apex-web
    kubectl rollout status deployment apex-graphics
    
    # 检查Pod状态
    kubectl get pods -n apex
    
    log_info "Kubernetes部署完成"
}

# 健康检查
health_check() {
    log_info "进行健康检查..."
    
    # 检查Web服务
    if curl -f http://localhost:8000/health > /dev/null 2>&1; then
        log_info "Web服务健康检查通过"
    else
        log_error "Web服务健康检查失败"
        exit 1
    fi
    
    # 检查图像服务
    if curl -f http://localhost:8001/health > /dev/null 2>&1; then
        log_info "图像服务健康检查通过"
    else
        log_error "图像服务健康检查失败"
        exit 1
    fi
    
    log_info "所有服务健康检查通过"
}

# 清理旧版本
cleanup() {
    log_info "清理旧版本..."
    
    # 清理旧的Docker镜像
    docker image prune -f
    
    # 清理未使用的容器和卷
    docker system prune -f
    
    # 清理旧的备份（保留7天）
    find "$BACKUP_DIR" -name "apex_backup_*" -mtime +7 -exec rm -rf {} \;
    
    log_info "清理完成"
}

# 主函数
main() {
    log_info "开始部署Apex系统，环境: $ENVIRONMENT"
    
    check_prerequisites
    backup_data
    build_docker_images
    
    if [ "$ENVIRONMENT" = "docker" ]; then
        deploy_docker
    elif [ "$ENVIRONMENT" = "kubernetes" ]; then
        deploy_kubernetes
    else
        log_error "不支持的环境: $ENVIRONMENT"
        exit 1
    fi
    
    health_check
    cleanup
    
    log_info "部署完成！"
}

# 执行主函数
main "$@"
```

### 5.2 监控和日志配置

```yaml
# prometheus.yml
global:
  scrape_interval: 15s
  evaluation_interval: 15s

rule_files:
  - "alert_rules.yml"

scrape_configs:
  - job_name: 'apex-web'
    static_configs:
      - targets: ['apex-web:8000']
    metrics_path: /metrics
    scrape_interval: 15s
    
  - job_name: 'apex-graphics'
    static_configs:
      - targets: ['apex-graphics:8001']
    metrics_path: /metrics
    scrape_interval: 15s
    
  - job_name: 'postgres'
    static_configs:
      - targets: ['postgres-exporter:9187']
    
  - job_name: 'redis'
    static_configs:
      - targets: ['redis-exporter:9121']
```

```yaml
# grafana/dashboard.yaml
apiVersion: 1
datasources:
  - name: Prometheus
    type: prometheus
    access: proxy
    orgId: 1
    url: http://prometheus:9090
    basicAuth: false
    isDefault: true
    version: 1
    editable: false

dashboards:
  - name: Apex Overview
    folder: Apex
    type: file
    options:
      path: /etc/grafana dashboards/apx-overview.json
        
  - name: Apex Graphics Service
    folder: Apex
    type: file
    options:
      path: /etc/grafana dashboards/apx-graphics.json
        
  - name: Database Performance
    folder: Apex
    type: file
    options:
      path: /etc/grafana dashboards/database.json
```

## 六、部署效果验证

### 6.1 压力测试配置

```yaml
# locustfile.py
from locust import HttpUser, task, between

class ApexUser(HttpUser):
    wait_time = between(1, 3)
    
    def on_start(self):
        # 用户登录
        self.client.post("/api/auth/login", json={
            "username": "test_user",
            "password": "test_password"
        })
    
    @task
    def get_question(self):
        """获取题目"""
        self.client.get("/api/practice/question")
    
    @task
    def submit_answer(self):
        """提交答案"""
        self.client.post("/api/practice/answer", json={
            "qid": 1,
            "answer": "test_answer",
            "duration_seconds": 30
        })
    
    @task
    def generate_image(self):
        """生成图像"""
        self.client.post("/api/images/generate", json={
            "type": "function",
            "content": "x^2 + 2*x + 1",
            "options": {
                "x_range": [-5, 5]
            }
        })
```

### 6.2 性能基准测试

```bash
# 性能测试脚本
#!/bin/bash

echo "开始性能基准测试..."

# 模拟100个用户，持续5分钟
locust -f locustfile.py --users=100 --spawn-rate=20 --run-time=5m --html=report.html

# 生成测试报告
echo "性能测试完成，报告已生成: report.html"
```

### 6.3 部署检查清单

```yaml
# deployment-checklist.yml
checklist:
  # 环境检查
  environment:
    - [ ] Docker环境已配置
    - [ ] Docker Compose已安装
    - [ ] 系统资源充足 (CPU>4核, 内存>16GB)
    - [ ] 网络连通性正常
  
  # 服务检查
  services:
    - [ ] Web服务启动正常
    - [ ] 图像生成服务启动正常
    - [ ] 数据库连接正常
    - [ ] Redis连接正常
    - [ ] Ollama服务启动正常
  
  # 功能检查
  functionality:
    - [ ] 用户注册登录正常
    - [ ] 题目获取功能正常
    - [ ] 答案提交功能正常
    - [ ] 图像生成功能正常
    - [ ] API响应时间<500ms
  
  # 性能检查
  performance:
    - [ ] 并发处理能力>50/秒
    - [ ] 内存使用率<80%
    - [ ] CPU使用率<70%
    - [ ] 数据库查询时间<100ms
  
  # 安全检查
  security:
    - [ ] SSL证书配置正确
    - [ ] 安全组规则正确
    - [ ] 数据库访问权限正确
    - [ ] 日志记录完整
```

通过以上部署架构实施，Apex系统将具备：
- 高可用性和可扩展性
- 成本优化的混合架构
- 考试级的图像生成能力
- 完整的监控和日志系统
- 自动化部署和运维能力