# Quick Reference: Agentic Architecture Patterns

Este documento tiene **snippets listos para copiar** de cada arquitectura agentica.

## 1. Orchestrator Template

```python
# Recibe tareas y las enruta a procesadores
def lambda_handler(event, context):
    sqs = boto3.client('sqs')
    lambda_client = boto3.client('lambda')
    
    queue_url = sqs.get_queue_url(QueueName='tasks')['QueueUrl']
    messages = sqs.receive_message(QueueUrl=queue_url, MaxNumberOfMessages=10)
    
    for msg in messages.get('Messages', []):
        task = json.loads(msg['Body'])
        
        # Route to processor
        lambda_client.invoke(
            FunctionName='processor',
            InvocationType='Event',
            Payload=json.dumps(task)
        )
        
        # Delete from queue
        sqs.delete_message(QueueUrl=queue_url, ReceiptHandle=msg['ReceiptHandle'])
    
    return {'statusCode': 200}
```

**Seed:**
```yaml
queues:
  - name: tasks
    visibility_timeout: 300
```

---

## 2. Processor Template

```python
# Lee S3, transforma, escribe S3
def lambda_handler(event, context):
    s3 = boto3.client('s3')
    
    # Read
    obj = s3.get_object(Bucket=event['bucket'], Key=event['key'])
    data = json.loads(obj['Body'].read())
    
    # Transform
    result = transform(data)
    
    # Write
    output_key = f"output/{event['id']}/result.json"
    s3.put_object(
        Bucket=event['bucket'],
        Key=output_key,
        Body=json.dumps(result)
    )
    
    return {'statusCode': 200, 'output_key': output_key}
```

---

## 3. Fan-Out/Fan-In Template

```python
# FAN-OUT: Invocar múltiples procesadores en paralelo
def fan_out(event, context):
    lambda_client = boto3.client('lambda')
    job_id = str(uuid.uuid4())
    
    for processor in ['image-processor', 'text-extractor', 'metadata-analyzer']:
        lambda_client.invoke(
            FunctionName=processor,
            InvocationType='Event',
            Payload=json.dumps({'job_id': job_id, **event})
        )

# FAN-IN: Esperar a que completen todos
def fan_in(event, context):
    dynamodb = boto3.client('dynamodb')
    s3 = boto3.client('s3')
    job_id = event['job_id']
    
    # Esperar a que las 3 invocaciones completen
    while True:
        item = dynamodb.get_item(TableName='jobs', Key={'job_id': {'S': job_id}})
        if item['Item']['completed_count']['N'] == '3':
            break
        time.sleep(1)
    
    # Combinar resultados
    combined = {}
    for name in ['image', 'text', 'metadata']:
        obj = s3.get_object(Bucket='output', Key=f"{job_id}/{name}.json")
        combined[name] = json.loads(obj['Body'].read())
    
    return combined
```

**Seed:**
```yaml
dynamodb:
  tables:
    - name: jobs
      pk: job_id
      attributes:
        completed_count: N
```

---

## 4. Event-Driven Chain Template

```python
# Agente 1: Validador
def validator(event, context):
    events = boto3.client('events')
    data = event['detail']
    
    if validate(data):
        # Emit success → triggers next agent
        events.put_events(Entries=[{
            'Source': 'pipeline',
            'DetailType': 'Validated',
            'Detail': json.dumps(data)
        }])
    else:
        # Send to DLQ
        sqs.send_message(QueueUrl=dlq_url, MessageBody=json.dumps(data))

# Agente 2: Enriquecedor (triggered by Validated event)
def enricher(event, context):
    events = boto3.client('events')
    data = event['detail']
    
    enriched = enrich(data)
    
    # Emit → triggers agent 3
    events.put_events(Entries=[{
        'Source': 'pipeline',
        'DetailType': 'Enriched',
        'Detail': json.dumps(enriched)
    }])
```

**Seed:**
```yaml
events:
  rules:
    - name: validate-rule
      event_pattern:
        source: ['pipeline']
        detail-type: ['Created']
      targets:
        - lambda: validator
    
    - name: enrich-rule
      event_pattern:
        source: ['pipeline']
        detail-type: ['Validated']
      targets:
        - lambda: enricher
```

---

## 5. SQS-Based Agent Chain

```python
# Agente A: Productor
def agent_a(event, context):
    sqs = boto3.client('sqs')
    result = process_a(event)
    
    sqs.send_message(
        QueueUrl=QUEUE_B_URL,
        MessageBody=json.dumps(result),
        MessageAttributes={
            'ProcessedBy': {'StringValue': 'agent-a', 'DataType': 'String'}
        }
    )

# Agente B: Consumer → Productor
def agent_b(event, context):
    sqs = boto3.client('sqs')
    
    for record in event['Records']:
        message = json.loads(record['Sns']['Message'])
        result = process_b(message)
        
        sqs.send_message(QueueUrl=QUEUE_C_URL, MessageBody=json.dumps(result))

# Agente C: Final consumer
def agent_c(event, context):
    for record in event['Records']:
        message = json.loads(record['Sns']['Message'])
        finalize(message)
```

**Seed:**
```yaml
queues:
  - name: agent-b-input
  - name: agent-c-input

topics:
  - name: agent-completion
    subscriptions:
      - sqs: agent-c-input
        raw: true
```

---

## 6. Error Handling & Retry Pattern

```python
def with_retry(operation, max_retries=3, backoff=0.1):
    """Retry with exponential backoff"""
    for attempt in range(1, max_retries + 1):
        try:
            return operation()
        except Exception as e:
            if attempt == max_retries:
                raise
            time.sleep(backoff * (2 ** attempt))

# Uso:
def lambda_handler(event, context):
    try:
        result = with_retry(lambda: s3.get_object(...))
    except Exception as e:
        # Update status as failed
        dynamodb.update_item(
            TableName='jobs',
            Key={'job_id': {'S': event['id']}},
            UpdateExpression='SET #status = :failed',
            ExpressionAttributeNames={'#status': 'status'},
            ExpressionAttributeValues={':failed': {'S': 'failed'}}
        )
        raise
```

---

## 7. Idempotency Pattern

```python
def process_job(job_id):
    # Check if already processed (idempotency)
    item = dynamodb.get_item(
        TableName='processed-jobs',
        Key={'job_id': {'S': job_id}}
    )
    
    if 'Item' in item:
        return item['Item']['result']  # Return cached result
    
    # Process
    result = do_work()
    
    # Store for future calls
    dynamodb.put_item(
        TableName='processed-jobs',
        Item={'job_id': {'S': job_id}, 'result': {'S': json.dumps(result)}}
    )
    
    return result
```

---

## 8. Monitoring & Metrics

```python
def publish_metrics(error_count, job_count):
    cloudwatch = boto3.client('cloudwatch')
    
    cloudwatch.put_metric_data(
        Namespace='MyAgents',
        MetricData=[
            {
                'MetricName': 'ErrorCount',
                'Value': error_count,
                'Unit': 'Count',
                'Timestamp': datetime.now()
            },
            {
                'MetricName': 'ErrorRate',
                'Value': (error_count / job_count * 100) if job_count > 0 else 0,
                'Unit': 'Percent',
                'Timestamp': datetime.now()
            }
        ]
    )
```

---

## 9. Testing Template

```python
@pytest.fixture
def aws_clients():
    return {
        's3': boto3.client('s3', endpoint_url='http://127.0.0.1:9297'),
        'sqs': boto3.client('sqs', endpoint_url='http://127.0.0.1:9297'),
        'lambda': boto3.client('lambda', endpoint_url='http://127.0.0.1:9297'),
    }

def test_orchestrator_workflow(aws_clients):
    # Setup
    aws_clients['s3'].put_object(Bucket='input', Key='data.json', Body=b'[1,2,3]')
    aws_clients['sqs'].send_message(QueueUrl=queue_url, MessageBody='...')
    
    # Execute
    response = aws_clients['lambda'].invoke(FunctionName='orchestrator')
    
    # Assert
    assert response['StatusCode'] == 200
```

---

## 10. Fault Injection for Testing

```bash
# Enable proxy with throttling
awsemu proxy start -d --bodies

# Configure in awsemu.toml
[proxy]
throttle = {service = "s3", delay_ms = 1000}  # Slow S3
fail = {service = "lambda", error_code = 503}  # Fail Lambda
fail = {service = "dynamodb", error_rate = 0.5}  # 50% fail rate

# Run tests with faults
pytest tests/ -v

# See which calls failed
awsemu proxy calls --failed-only
```

---

## Common DynamoDB Patterns

```python
# Update with transaction
dynamodb.update_item(
    TableName='jobs',
    Key={'job_id': {'S': job_id}},
    UpdateExpression='SET #status = :status, completed_at = :now',
    ExpressionAttributeNames={'#status': 'status'},
    ExpressionAttributeValues={
        ':status': {'S': 'completed'},
        ':now': {'N': str(int(datetime.now().timestamp()))}
    }
)

# Conditional update (only if status is "processing")
dynamodb.update_item(
    TableName='jobs',
    Key={'job_id': {'S': job_id}},
    UpdateExpression='SET #status = :new_status',
    ConditionExpression='#status = :current_status',
    ExpressionAttributeNames={'#status': 'status'},
    ExpressionAttributeValues={
        ':current_status': {'S': 'processing'},
        ':new_status': {'S': 'completed'}
    }
)

# Scan with filter
response = dynamodb.scan(
    TableName='jobs',
    FilterExpression='#status = :status AND #timestamp > :one_hour_ago',
    ExpressionAttributeNames={
        '#status': 'status',
        '#timestamp': 'timestamp'
    },
    ExpressionAttributeValues={
        ':status': {'S': 'failed'},
        ':one_hour_ago': {'N': str(int((time.time() - 3600)))}
    }
)
```

---

## Running Examples

```bash
# Start emulator
awsemu up --seed seeds/agentic-orchestration.yaml

# Deploy Lambda functions
awsemu lambda deploy ./orchestrator --name agent-orchestrator
awsemu lambda deploy ./processor --name agent-processor
awsemu lambda deploy ./monitor --name agent-monitor

# Run workflow
awsemu exec -- python run_workflow.py

# Run tests
awsemu exec -- pytest tests/ -v

# Debug with proxy
awsemu proxy start -d --bodies
awsemu exec --proxy -- pytest tests/

# Check results
awsemu s3 ls processing-output/
awsemu ddb query job-status --pk <job-id>
awsemu logs --grep ERROR -f
```

---

## See Also

- [Full Agentic Architectures Guide](../docs/agentic-architectures.md)
- [Complete Working Example](../examples/agentic-system/)
- [Services Reference](../docs/services.md)
- [Proxy & Fault Injection](../docs/proxy.md)
