# Apex 服务器架构设计方案

## 一、架构概述

基于当前 Apex v5 的现状和需求，设计一个混合架构，兼顾本地计算优化和AI能力，支持高质量数学图像生成。

### 核心原则：
1. **计算分层**：纯数学计算 → 本地处理 → 云服务
2. **图像质量优先**：考试级图像质量，支持SVG/PNG双格式
3. **成本优化**：本地为主，模型调用为辅
4. **可扩展性**：支持GPU/CPU混合部署

## 二、架构分层

```
┌─────────────────────────────────────────────────────────────┐
│                        用户层                                │
│  ┌─────────────┐  ┌─────────────┐  ┌─────────────┐        │
│  │ Web前端     │  │ 移动端      │  │ API客户端   │        │
│  └─────────────┘  └─────────────┘  └─────────────┘        │
└─────────────────────────────────────────────────────────────┘
                              │
┌─────────────────────────────────────────────────────────────┐
│                       API网关层                              │
│  ┌─────────────┐  ┌─────────────┐  ┌─────────────┐        │
│  │ 认证路由    │  │ 负载均衡    │  │ 限流熔断    │        │
│  └─────────────┘  └─────────────┘  └─────────────┘        │
└─────────────────────────────────────────────────────────────┘
                              │
┌─────────────────────────────────────────────────────────────┐
│                        应用层                                │
│  ┌─────────────┐  ┌─────────────┐  ┌─────────────┐        │
│  │ 学习引擎    │  │ 图像生成    │  │ 用户管理    │        │
│  └─────────────┘  └─────────────┘  └─────────────┘        │
└─────────────────────────────────────────────────────────────┘
                              │
┌─────────────────────────────────────────────────────────────┐
│                        计算层                                 │
│  ┌─────────────┐  ┌─────────────┐  ┌─────────────┐        │
│  │ 本地计算    │  │ 模型推理    │  │ 数据处理    │        │
│  │ - SymPy     │  │ - Ollama   │  │ - Redis     │        │
│  │ - NumPy     │  │ - OpenAI    │  │ - 数据库    │        │
│  │ - 图像引擎  │  │ - 本地LLM  │  │ - 缓存      │        │
│  └─────────────┘  └─────────────┘  └─────────────┘        │
└─────────────────────────────────────────────────────────────┘
                              │
┌─────────────────────────────────────────────────────────────┐
│                        基础设施层                            │
│  ┌─────────────┐  ┌─────────────┐  ┌─────────────┐        │
│  │ 容器编排    │  │ 监控日志    │  │ 存储卷     │        │
│  └─────────────┘  └─────────────┘  └─────────────┘        │
└─────────────────────────────────────────────────────────────┘
```

## 三、服务器配置方案

### 3.1 小型部署（单台服务器）
```yaml
规格：8核16GB，无GPU
用途：开发、测试、小型部署
服务：
  - Web应用（CPU）
  - 本地Ollama（CPU）
  - Redis缓存
  - PostgreSQL数据库
  - 图像生成服务（CPU渲染）

部署方式：Docker Compose
```

### 3.2 中型部署（2-3台服务器）
```yaml
配置：
  - 应用服务器：4核8GB x 2（负载均衡）
  - 计算服务器：8核32GB + GPU x 1（CUDA加速）
  - 数据库服务器：8核16GB
  - 存储：200GB SSD

服务分布：
  - 应用层：2台（主备）
  - 计算层：1台（GPU加速）
  - 数据层：1台
```

### 3.3 大型部署（云服务）
```yaml
云平台：AWS/Azure/阿里云
配置：
  - 应用服务器：Auto Scaling组
  - 计算服务器：GPU实例（可选）
  - 数据库：RDS/托管数据库
  - 存储：对象存储（S3/MinIO）
  - 缓存：Redis集群

特性：
  - 自动伸缩
  - 负载均衡
  - 多区域部署
  - 监控告警
```

## 四、GPU决策矩阵

| 场景 | GPU需求 | 原因 | 推荐配置 |
|------|---------|------|----------|
| 本地图像生成 | 不需要 | CPU渲染足够 | CPU |
| Ollama本地运行 | 推荐7B以下模型 | 内存占用大 | CPU/小GPU |
| Ollama大模型(13B+) | 需要 | GPU加速推理 | GPU |
| 批量图像生成 | 需要 | 并行处理需求 | GPU |
| API调用高峰 | 需要 | 并发性能 | GPU |

## 五、混合计算策略

### 5.1 计算任务分类
```python
TASK_PRIORITY = {
    # 高优先级：本地计算（0成本，即时响应）
    'sympy_calculation': {'local': True, 'cost': 0, 'latency': 'ms'},
    'numpy_computation': {'local': True, 'cost': 0, 'latency': 'ms'},
    'image_generation': {'local': True, 'cost': 0, 'latency': 's'},
    
    # 中优先级：本地模型（低延迟，免费）
    'ollama_small': {'local': True, 'cost': 0, 'latency': 's'},
    'ollama_medium': {'local': True, 'cost': 0, 'latency': 's'},
    
    # 低优先级：云端API（高质量，成本高）
    'openai_large': {'cloud': True, 'cost': '$', 'latency': '3s'},
    'gpt4_reasoning': {'cloud': True, 'cost: '$$', 'latency': '5s'},
}
```

### 5.2 智能路由逻辑
```python
def route_task(task_type: str, payload: dict):
    """智能任务路由"""
    priority = TASK_PRIORITY.get(task_type, {})
    
    # 检查本地可用性
    if priority.get('local'):
        if check_local_availability(task_type):
            return execute_local(task_type, payload)
    
    # 检查云端可用性
    if priority.get('cloud'):
        if check_cloud_availability():
            return execute_cloud(task_type, payload)
    
    # 默认降级处理
    return fallback_method(task_type, payload)
```

## 六、图像生成架构

### 6.1 图像生成服务设计
```yaml
服务名称：apex-image-generator
端口：8080
配置：
  - DPI级别：150, 300, 600
  - 输出格式：SVG, PNG
  - 风格模板：exam, default, presentation
  - 缓存策略：Redis + 本地文件缓存

API端点：
  POST /api/v1/generate/function   # 函数图像
  POST /api/v1/generate/geometry  # 几何图形
  POST /api/v1/generate/statistics # 统计图表
  POST /api/v1/batch/generate     # 批量生成
```

### 6.2 图像质量保证
```python
IMAGE_QUALITY_STANDARDS = {
    'exam': {
        'dpi': 300,
        'format': 'PNG',
        'background': 'white',
        'fonts': ['DejaVu Sans', 'Arial'],
        'line_width': 1.5,
        'grid_style': ':'
    },
    'web': {
        'dpi': 150,
        'format': 'SVG',
        'background': 'transparent',
        'fonts': ['Arial'],
        'line_width': 2,
        'grid_style': '--'
    }
}
```

## 七、部署架构图

### Docker Compose配置（小型部署）
```yaml
version: '3.8'
services:
  web:
    build: ./apex-web
    ports: ["8000:8000"]
    depends_on:
      - db
      - redis
      - image-gen
    environment:
      - DB_HOST=db
      - REDIS_HOST=redis
      
  image-gen:
    build: ./apex-graphics
    ports: ["8080:8080"]
    volumes:
      - ./images:/app/output
    environment:
      - DPI=300
      - MAX_CONCURRENT=10
      
  ollama:
    image: ollama/ollama
    ports: ["11434:11434"]
    volumes:
      - ollama_data:/root/.ollama
      
  redis:
    image: redis:7-alpine
    ports: ["6379:6379"]
    
  db:
    image: postgres:15
    environment:
      POSTGRES_DB: apex
      POSTGRES_USER: apex
      POSTGRES_PASSWORD: apex
    volumes:
      - postgres_data:/var/lib/postgresql/data
```

### Kubernetes配置（云部署）
```yaml
# k8s-deployment.yaml
apiVersion: apps/v1
kind: Deployment
metadata:
  name: apex-web
spec:
  replicas: 3
  selector:
    matchLabels:
      app: apex-web
  template:
    spec:
      containers:
      - name: web
        image: apex/web:latest
        resources:
          requests:
            memory: "512Mi"
            cpu: "250m"
          limits:
            memory: "1Gi"
            cpu: "500m"
        env:
        - name: GPU_ENABLED
          value: "false"
```

## 八、性能优化策略

### 8.1 缓存策略
```yaml
缓存层次：
  - L1: 本地内存缓存（<1s）
  - L2: Redis缓存（<10ms）
  - L3: 本地文件缓存（<100ms）
  
缓存策略：
  - 图像生成结果缓存（永久）
  - 计算结果缓存（TTL: 1小时）
  - 模型响应缓存（TTL: 30分钟）
```

### 8.2 负载均衡
```python
负载均衡策略：
  - Round Robin: 基础负载均衡
  - Weighted: 基于服务器性能权重
  - Least Connections: 最少连接数优先
  - Geo-based: 地理位置就近选择
```

## 九、监控和告警

### 9.1 关键指标
```yaml
性能指标：
  - 响应时间: < 500ms (95%)
  - 错误率: < 1%
  - 并发数: < 1000
  - 内存使用: < 80%
  
业务指标：
  - 图像生成成功率: > 99%
  - 模型调用成功率: > 95%
  - 用户满意度: > 90%
```

### 9.2 告警规则
```python
告警规则：
  - CPU使用率 > 80%: 严重
  - 内存使用率 > 85%: 严重
  - 响应时间 > 2s: 警告
  - 错误率 > 5%: 警告
  - GPU温度 > 75°C: 警告
```

## 十、成本优化

### 10.1 成本分析
```yaml
本地成本：
  - 计算：0元
  - 存储：$0.1/GB/月
  - 网络：$0.05/GB
  
云成本：
  - CPU: $0.04/小时
  - GPU: $0.50-2.00/小时
  - 存储：$0.02-0.20/GB/月
```

### 10.2 优化建议
1. **本地优先策略**：90%计算在本地完成
2. **GPU弹性伸缩**：根据负载动态增减
3. **智能调度**：错峰使用云资源
4. **缓存预热**：提前加载常用资源

## 十一、总结

该架构设计实现了：
- ✅ 高质量数学图像生成（考试级标准）
- ✅ 混合计算策略（本地为主，云端为辅）
- ✅ 可扩展部署（小到大型环境）
- ✅ 成本优化（智能资源调度）
- ✅ 高可用性（故障转移和负载均衡）

可以根据实际需求选择合适的部署规模，从小型测试到云端大规模部署均可支持。