# Agentic Architectures with AWS Emulator

This guide shows practical architectures for building multi-agent systems with AWS services using `awsemu`. Each architecture is fully testable locally with the emulator before deploying to AWS.

## Why Test Agentic Systems Locally?

Agentic systems involve coordination between multiple AI agents, Lambda functions, and AWS services. Testing locally with `awsemu` gives you:

- **No AWS costs** during development
- **Instant feedback** without deployment delays
- **Reproducible data** via seeds (deterministic testing)
- **Fault injection** to test agent error handling
- **Full observability** with logs and metrics
- **Safe iteration** before touching production

---

## Architecture 1: Multi-Agent Orchestration (3 Agents + S3 + Lambda)

A system where three agents coordinate to process data: an orchestrator, a processor, and a monitor.

### System Diagram

```
Input → Orchestrator Agent → Processor Agent → Output S3
         (coordinates)      (transforms)
            ↓
         Monitor Agent (audits, cleans up)
```

### Components

| Agent | Responsibility | Triggers |
|-------|-----------------|----------|
| **Orchestrator** | Routes tasks to processors, tracks job status | SQS messages, EventBridge events |
| **Processor** | Reads S3, transforms data, writes results | Lambda invocation from Orchestrator |
| **Monitor** | Audits logs, cleans temp files, alerts | Scheduled EventBridge or completion SNS |

### Implementation

**Directory structure:**
```
examples/agentic-system/
├── orchestrator/
│   ├── lambda_function.py
│   └── requirements.txt
├── processor/
│   ├── lambda_function.py
│   └── requirements.txt
├── monitor/
│   ├── lambda_function.py
│   └── requirements.txt
├── seeds/
│   └── agentic-orchestration.yaml
├── tests/
│   ├── test_orchestrator.py
│   ├── test_processor.py
│   └── test_monitor.py
└── README.md
```

**Seed file** (`seeds/agentic-orchestration.yaml`):
```yaml
version: 1

# Input and output buckets
s3:
  buckets:
    - name: input-data
      versioning: true
    - name: processing-output
      versioning: false
    - name: archives
      lifecycle:
        - prefix: temp/
          expiration: 1  # days

# Inter-agent communication
sqs:
  queues:
    - name: orchestrator-tasks
      visibility_timeout: 300
    - name: processor-results
      visibility_timeout: 300
    - name: monitor-events
      visibility_timeout: 300

# Shared state between agents
dynamodb:
  tables:
    - name: job-status
      pk: job-id
      sk: timestamp
      ttl: 86400  # 24 hours
    - name: agent-state
      pk: agent-id
      sk: timestamp
      ttl: 86400

# Notifications
sns:
  topics:
    - name: processor-notifications
    - name: monitor-alerts

# CloudWatch logs (auto-created by Lambda)
logs:
  groups:
    - name: /aws/lambda/agent-orchestrator
      retention: 7
    - name: /aws/lambda/agent-processor
      retention: 7
    - name: /aws/lambda/agent-monitor
      retention: 7
```

**Agent code examples:**

```python
# orchestrator/lambda_function.py
import boto3
import json
from datetime import datetime

sqs = boto3.client('sqs')
lambda_client = boto3.client('lambda')
dynamodb = boto3.client('dynamodb')

def lambda_handler(event, context):
    """Orchestrator: routes tasks to processors"""
    
    queue_url = sqs.get_queue_url(QueueName='orchestrator-tasks')['QueueUrl']
    
    # Receive task from SQS
    messages = sqs.receive_message(QueueUrl=queue_url, MaxNumberOfMessages=1)
    
    for msg in messages.get('Messages', []):
        task = json.loads(msg['Body'])
        job_id = task['id']
        
        # Record job status as "processing"
        dynamodb.put_item(
            TableName='job-status',
            Item={
                'job-id': {'S': job_id},
                'timestamp': {'N': str(int(datetime.now().timestamp()))},
                'status': {'S': 'processing'},
                'bucket': {'S': task['bucket']},
                'key': {'S': task['key']},
            }
        )
        
        # Invoke processor Lambda
        response = lambda_client.invoke(
            FunctionName='agent-processor',
            InvocationType='Event',  # async
            Payload=json.dumps(task)
        )
        
        # Notify monitor
        lambda_client.invoke(
            FunctionName='agent-monitor',
            InvocationType='Event',
            Payload=json.dumps({
                'event': 'processing_started',
                'job_id': job_id
            })
        )
        
        # Delete from queue
        sqs.delete_message(QueueUrl=queue_url, ReceiptHandle=msg['ReceiptHandle'])
    
    return {'statusCode': 200, 'body': 'Orchestration complete'}
```

```python
# processor/lambda_function.py
import boto3
import json
from datetime import datetime

s3 = boto3.client('s3')
sns = boto3.client('sns')
dynamodb = boto3.client('dynamodb')

def lambda_handler(event, context):
    """Processor: transforms data from S3"""
    
    bucket = event['bucket']
    key = event['key']
    job_id = event['id']
    
    try:
        # Read from S3
        obj = s3.get_object(Bucket=bucket, Key=key)
        data = json.loads(obj['Body'].read())
        
        # Transform
        processed = [{'value': item * 2, 'timestamp': int(datetime.now().timestamp())} 
                     for item in data]
        
        # Write result to S3
        output_key = f"processed/{job_id}/result.json"
        s3.put_object(
            Bucket=bucket,
            Key=output_key,
            Body=json.dumps(processed),
            ContentType='application/json'
        )
        
        # Update status
        dynamodb.put_item(
            TableName='job-status',
            Item={
                'job-id': {'S': job_id},
                'timestamp': {'N': str(int(datetime.now().timestamp()))},
                'status': {'S': 'completed'},
                'output_key': {'S': output_key},
            }
        )
        
        # Notify via SNS
        sns.publish(
            TopicArn='arn:aws:sns:us-east-1:123456789012:processor-notifications',
            Message=json.dumps({'job_id': job_id, 'status': 'completed'})
        )
        
    except Exception as e:
        # Update status as failed
        dynamodb.put_item(
            TableName='job-status',
            Item={
                'job-id': {'S': job_id},
                'timestamp': {'N': str(int(datetime.now().timestamp()))},
                'status': {'S': 'failed'},
                'error': {'S': str(e)},
            }
        )
        raise
    
    return {'statusCode': 200, 'job_id': job_id}
```

```python
# monitor/lambda_function.py
import boto3
import json
from datetime import datetime, timedelta

logs = boto3.client('logs')
cloudwatch = boto3.client('cloudwatch')
s3 = boto3.client('s3')
dynamodb = boto3.client('dynamodb')

def lambda_handler(event, context):
    """Monitor: audits, alerts, cleans up"""
    
    # Check for errors in processor logs
    response = logs.filter_log_events(
        logGroupName='/aws/lambda/agent-processor',
        startTime=int((datetime.now() - timedelta(hours=1)).timestamp() * 1000),
        filterPattern='ERROR'
    )
    
    error_count = len(response['events'])
    
    if error_count > 0:
        # Publish metric
        cloudwatch.put_metric_data(
            Namespace='Agents',
            MetricData=[{
                'MetricName': 'ProcessorErrors',
                'Value': error_count,
                'Unit': 'Count',
                'Timestamp': datetime.now()
            }]
        )
    
    # Clean up old temp files from S3 (older than 24 hours)
    bucket = 'archives'
    paginator = s3.get_paginator('list_objects_v2')
    
    for page in paginator.paginate(Bucket=bucket, Prefix='temp/'):
        for obj in page.get('Contents', []):
            age_days = (datetime.now(obj['LastModified'].tzinfo) - obj['LastModified']).days
            if age_days > 1:
                s3.delete_object(Bucket=bucket, Key=obj['Key'])
    
    return {'statusCode': 200, 'errors_found': error_count}
```

**Test file:**

```python
# tests/test_orchestrator.py
import boto3
import json
import pytest

@pytest.fixture(scope='session')
def emulator():
    """Start emulator with seed"""
    import subprocess
    import time
    
    proc = subprocess.Popen(['awsemu', 'up', '--seed', 'seeds/agentic-orchestration.yaml'])
    time.sleep(2)
    yield
    proc.terminate()

def test_orchestrator_workflow(emulator):
    """Test full orchestration workflow"""
    
    s3 = boto3.client('s3', endpoint_url='http://127.0.0.1:9297')
    sqs = boto3.client('sqs', endpoint_url='http://127.0.0.1:9297')
    lambda_client = boto3.client('lambda', endpoint_url='http://127.0.0.1:9297')
    
    # Create test data
    test_data = [1, 2, 3, 4, 5]
    s3.put_object(
        Bucket='input-data',
        Key='batch-001.json',
        Body=json.dumps(test_data)
    )
    
    # Send task to orchestrator queue
    queue_url = sqs.get_queue_url(QueueName='orchestrator-tasks')['QueueUrl']
    sqs.send_message(
        QueueUrl=queue_url,
        MessageBody=json.dumps({
            'id': 'test-job-001',
            'bucket': 'input-data',
            'key': 'batch-001.json'
        })
    )
    
    # Invoke orchestrator
    response = lambda_client.invoke(
        FunctionName='agent-orchestrator',
        InvocationType='RequestResponse'
    )
    
    assert response['StatusCode'] == 200
    
    # Verify processor created output
    s3.head_object(Bucket='processing-output', Key='processed/test-job-001/result.json')
```

**How to run:**

```bash
cd examples/agentic-system

# Start emulator with seed
awsemu up --seed seeds/agentic-orchestration.yaml

# In another terminal: deploy Lambda functions
awsemu lambda deploy ./orchestrator --name agent-orchestrator
awsemu lambda deploy ./processor --name agent-processor
awsemu lambda deploy ./monitor --name agent-monitor

# Run tests
awsemu exec -- pytest tests/ -v

# Trigger a workflow
awsemu sqs send orchestrator-tasks '{
  "id": "task-001",
  "bucket": "input-data",
  "key": "batch-001.json"
}'

# Monitor with proxy
awsemu proxy start -d --bodies
awsemu exec --proxy -- python run_workflow.py

# Inspect results
awsemu s3 ls processing-output/
awsemu ddb query job-status --pk task-001
awsemu logs --grep ERROR --follow
```

---

## Architecture 2: Data Pipeline with Fan-Out/Fan-In

Multiple processors handle different aspects of the same data in parallel, then a joiner combines results.

### System Diagram

```
Input S3 → Fan-Out Lambda
  ├→ Image Processor Lambda → S3
  ├→ Text Extractor Lambda → S3
  ├→ Metadata Analyzer Lambda → S3
  └→ Joiner Lambda (waits for all 3) → Final Output S3
```

### Key Pattern

```python
# fan_out_lambda.py
def lambda_handler(event, context):
    """Splits work and invokes multiple processors"""
    
    file_key = event['key']
    job_id = str(uuid.uuid4())
    
    # Invoke all processors in parallel
    for processor in ['image-processor', 'text-extractor', 'metadata-analyzer']:
        lambda_client.invoke(
            FunctionName=processor,
            InvocationType='Event',
            Payload=json.dumps({'job_id': job_id, 'key': file_key})
        )
    
    # Store job state in DynamoDB with counter
    dynamodb.put_item(
        TableName='pipeline-jobs',
        Item={
            'job_id': {'S': job_id},
            'status': {'S': 'processing'},
            'processors_completed': {'N': '0'},  # Increment by each processor
            'required': {'N': '3'}
        }
    )

# joiner_lambda.py
def lambda_handler(event, context):
    """Waits for all processors, then combines results"""
    
    job_id = event['job_id']
    
    # Poll until all 3 processors complete
    while True:
        item = dynamodb.get_item(TableName='pipeline-jobs', Key={'job_id': {'S': job_id}})
        completed = int(item['Item']['processors_completed']['N'])
        required = int(item['Item']['required']['N'])
        
        if completed == required:
            break
        time.sleep(1)
    
    # Fetch and combine all results
    image_result = s3.get_object(Bucket='output', Key=f'{job_id}/images.json')
    text_result = s3.get_object(Bucket='output', Key=f'{job_id}/text.json')
    metadata_result = s3.get_object(Bucket='output', Key=f'{job_id}/metadata.json')
    
    combined = {
        'images': json.loads(image_result['Body'].read()),
        'text': json.loads(text_result['Body'].read()),
        'metadata': json.loads(metadata_result['Body'].read())
    }
    
    # Write final result
    s3.put_object(
        Bucket='output',
        Key=f'{job_id}/final.json',
        Body=json.dumps(combined)
    )
```

---

## Architecture 3: Event-Driven Agent Chain

Agents react to events and pass work through a pipeline via EventBridge and SNS.

### System Diagram

```
EventBridge Rule
  ↓
Lambda: Validator (checks format)
  ↓ (success event)
Lambda: Enricher (adds metadata)
  ↓ (enrichment event)
Lambda: Storage (archives to S3)
  ↓ (archived event)
Lambda: Notifier (sends alerts)
```

### Implementation

```yaml
# seed.yaml
events:
  rules:
    - name: validation-rule
      event_pattern:
        source: ['order.system']
        detail-type: ['OrderCreated']
      targets:
        - lambda: order-validator
        - dead_letter_queue: validation-dlq

    - name: enrichment-rule
      event_pattern:
        source: ['order.system']
        detail-type: ['OrderValidated']
      targets:
        - lambda: order-enricher

    - name: storage-rule
      event_pattern:
        source: ['order.system']
        detail-type: ['OrderEnriched']
      targets:
        - lambda: order-storage

    - name: notification-rule
      event_pattern:
        source: ['order.system']
        detail-type: ['OrderStored']
      targets:
        - sns: order-notifications

topics:
  - name: order-notifications
```

```python
# validators.py
def order_validator(event, context):
    """Validates order format and business rules"""
    
    order = event['detail']
    
    try:
        # Validation logic
        assert order.get('customer_id')
        assert order.get('total') > 0
        assert len(order.get('items', [])) > 0
        
        # Emit success event (triggers enricher)
        events = boto3.client('events')
        events.put_events(
            Entries=[{
                'Source': 'order.system',
                'DetailType': 'OrderValidated',
                'Detail': json.dumps(order)
            }]
        )
        
    except AssertionError as e:
        # Emit failure event (DLQ)
        sqs = boto3.client('sqs')
        sqs.send_message(
            QueueUrl='validation-dlq-url',
            MessageBody=json.dumps({'order': order, 'error': str(e)})
        )
        raise
```

---

## Architecture 4: Agent with Fault Injection Testing

Test how agents handle AWS errors and timeouts using `awsemu proxy`.

### Setup

```bash
# In awsemu.toml
[proxy]
enabled = true
throttle = {service = "s3", delay_ms = 100}
fail = {service = "lambda", error_code = 503}  # Simulate failures
```

### Test

```python
def test_processor_handles_s3_timeout():
    """Processor should retry and eventually succeed"""
    
    # Proxy is throttling S3 by 100ms per call
    start = time.time()
    
    response = lambda_client.invoke(
        FunctionName='agent-processor',
        Payload=json.dumps({'bucket': 'input', 'key': 'data.json'})
    )
    
    # Should complete despite throttling
    assert response['StatusCode'] == 200
    duration = time.time() - start
    assert duration > 0.1  # Throttled
```

---

## Architecture 5: Real-Time Agent Collaboration via SQS

Agents communicate and coordinate through message queues.

### Message Flow

```
Agent A (Producer)
  → SQS Queue A
    → Agent B (Consumer)
      → Processes
      → SQS Queue B
        → Agent C (Consumer)
          → Final output
```

### Implementation

```python
# agent_a.py - Producer
def lambda_handler(event, context):
    sqs = boto3.client('sqs')
    
    # Process input
    result = compute(event)
    
    # Send to next agent
    sqs.send_message(
        QueueUrl=os.environ['QUEUE_A_URL'],
        MessageBody=json.dumps(result),
        MessageAttributes={
            'ProcessedBy': {'StringValue': 'agent-a', 'DataType': 'String'},
            'Timestamp': {'StringValue': str(datetime.now().isoformat()), 'DataType': 'String'}
        }
    )

# agent_b.py - Consumer/Producer
def lambda_handler(event, context):
    sqs = boto3.client('sqs')
    
    for record in event['Records']:
        message = json.loads(record['Sns']['Message'])
        
        # Process previous agent's output
        result = enrich(message)
        
        # Send to next agent
        sqs.send_message(QueueUrl=os.environ['QUEUE_B_URL'], MessageBody=json.dumps(result))
```

**Seed configuration:**

```yaml
queues:
  - name: agent-a-output
    visibility_timeout: 60
  - name: agent-b-output
    visibility_timeout: 60
  - name: agent-c-output
    visibility_timeout: 60

topics:
  - name: agent-completion
    subscriptions:
      - sqs: agent-c-output
        raw: true
```

---

## Testing Your Agentic System

### 1. Unit Tests (Local)

```bash
pytest tests/test_agents.py -v
```

### 2. Integration Tests (with Emulator)

```bash
awsemu exec -- pytest tests/integration/ -v
```

### 3. E2E Tests with Fault Injection

```bash
# Enable proxy with faults
awsemu proxy start -d --bodies

# Run with fault simulation
export AWS_FAULT_PROFILE=aggressive  # from awsemu.toml
awsemu exec --proxy -- pytest tests/e2e/ -v

# Check which calls failed due to faults
awsemu proxy calls --failed-only
```

### 4. Load Testing

```python
# tests/load_test.py
def test_agent_throughput():
    """Send 100 messages and measure latency"""
    
    import concurrent.futures
    
    def send_task(i):
        sqs.send_message(
            QueueUrl=queue_url,
            MessageBody=json.dumps({'id': f'task-{i}'})
        )
        return i
    
    with concurrent.futures.ThreadPoolExecutor(max_workers=10) as executor:
        results = list(executor.map(send_task, range(100)))
    
    assert len(results) == 100
```

---

## Best Practices

### 1. Use Deterministic Seeds

```yaml
# Always start with the same state
s3:
  buckets:
    - name: input-data
      objects:
        - key: test-batch.json
          from: ./fixtures/test-batch.json
```

### 2. Log Everything

```python
import json
print(json.dumps({
    'agent': 'processor',
    'job_id': job_id,
    'status': 'processing',
    'input_size': len(data),
    'timestamp': datetime.now().isoformat()
}))
```

### 3. Implement Idempotency

```python
# Use job_id as dedup key to handle retries
def process_job(job_id):
    # Check if already processed
    item = dynamodb.get_item(TableName='jobs', Key={'job_id': {'S': job_id}})
    if item.get('Item'):
        return item['Item']  # Return previous result
    
    # Process
    result = do_work()
    
    # Store for idempotency
    dynamodb.put_item(TableName='jobs', Item={'job_id': {'S': job_id}, ...})
    return result
```

### 4. Use DynamoDB for Job State

```python
# Always persist state between invocations
dynamodb.put_item(
    TableName='job-state',
    Item={
        'job_id': {'S': job_id},
        'status': {'S': 'processing'},
        'timestamp': {'N': str(int(time.time()))},
        'retries': {'N': '0'}
    }
)
```

### 5. Test Error Paths

```python
def test_processor_handles_missing_s3_object():
    """Should fail gracefully when S3 object doesn't exist"""
    
    response = lambda_client.invoke(
        FunctionName='agent-processor',
        Payload=json.dumps({'bucket': 'input', 'key': 'nonexistent.json'})
    )
    
    # Should fail fast with clear error
    assert response['FunctionError'] == 'Unhandled'
```

---

## Migration to AWS

Once your agents work locally with `awsemu`:

1. **Export your seed as CloudFormation:**
   ```bash
   awsemu seed export seed.yaml --format cloudformation > infrastructure.yaml
   ```

2. **Deploy Lambda functions to AWS:**
   ```bash
   aws lambda create-function \
     --function-name agent-orchestrator \
     --runtime python3.11 \
     --handler lambda_function.lambda_handler \
     --zip-file fileb://orchestrator.zip
   ```

3. **Run the same tests against AWS:**
   ```bash
   # Point to real AWS (remove emulator env vars)
   unset AWS_ENDPOINT_URL_S3
   pytest tests/ -v  # Same tests, real AWS
   ```

4. **Use `awsemu check` to validate compatibility:**
   ```bash
   awsemu check  # Find operations the emulator doesn't yet support
   ```

---

## See Also

- [MCP Server for Agents](agents.md): Use `awsemu mcp` to give AI agents safe tools
- [Proxy & Fault Injection](proxy.md): Test error handling
- [Seeds & Snapshots](seeds.md): Reproducible test data
- [Services Guide](services.md): What each AWS service supports in the emulator

