# Agentic System: Multi-Agent Orchestration Example

This example demonstrates a **3-agent system** that coordinates data processing using AWS Lambda, S3, SQS, and DynamoDB—all tested locally with AWS Emulator.

## The System

```
Input (SQS)
  ↓
Orchestrator Agent
  ├→ Tracks job status (DynamoDB)
  └→ Invokes Processor Lambda
       ↓
   Processor Agent
   ├→ Reads from S3
   ├→ Transforms data
   ├→ Writes to S3
   └→ Updates status (DynamoDB)
       ↓
   Monitor Agent (continuous)
   ├→ Audits logs
   ├→ Cleans temp files
   └→ Publishes metrics
```

## Quick Start

### 1. Start the emulator with seed data

```bash
cd examples/agentic-system
awsemu up --seed seeds/agentic-orchestration.yaml
```

This creates:
- S3 buckets: `input-data`, `processing-output`, `archives`
- SQS queues: `orchestrator-tasks`, `processor-results`, `monitor-events`
- DynamoDB tables: `job-status`, `agent-state`
- SNS topics: `processor-notifications`

### 2. Deploy Lambda functions

```bash
awsemu lambda deploy ./orchestrator --name agent-orchestrator
awsemu lambda deploy ./processor --name agent-processor
awsemu lambda deploy ./monitor --name agent-monitor
```

### 3. Create test data and send a task

```bash
# Create test data
echo '[1, 2, 3, 4, 5]' > /tmp/test.json
awsemu s3 put /tmp/test.json input-data/batch-001.json

# Send orchestration task to SQS
awsemu sqs send orchestrator-tasks '{
  "id": "task-001",
  "bucket": "input-data",
  "key": "batch-001.json"
}'
```

### 4. Trigger the orchestrator

```bash
awsemu lambda invoke agent-orchestrator
```

### 5. Check results

```bash
# See job status
awsemu ddb query job-status --pk task-001

# Check processor output
awsemu s3 ls processing-output/task-001/

# View processor logs
awsemu logs --grep "agent-processor"
```

## Testing

Run the full test suite:

```bash
# Unit tests (no emulator needed)
pytest tests/unit/ -v

# Integration tests (requires emulator)
awsemu exec -- pytest tests/integration/ -v
```

### Individual Test Examples

**Test orchestrator routing:**
```bash
pytest tests/integration/test_orchestrator.py::test_routes_to_processor -v
```

**Test processor data transformation:**
```bash
pytest tests/integration/test_processor.py::test_transforms_input_correctly -v
```

**Test monitor cleanup:**
```bash
pytest tests/integration/test_monitor.py::test_cleans_expired_files -v
```

## Development Workflow

### Add more input data

```bash
# Create a CSV file
cat > /tmp/data.csv << 'EOF'
id,value
1,100
2,200
3,300
EOF

awsemu s3 put /tmp/data.csv input-data/data.csv
```

### Monitor in real-time

```bash
# Terminal 1: Watch job status updates
awsemu watch --table job-status

# Terminal 2: Stream logs
awsemu logs -f

# Terminal 3: Send new tasks
awsemu sqs send orchestrator-tasks '{"id":"task-002","bucket":"input-data","key":"data.csv"}'
```

### Test fault scenarios

```bash
# Enable proxy with fault injection
awsemu proxy start -d --bodies

# Configure faults (in awsemu.toml)
# [proxy]
# throttle = {service = "s3", delay_ms = 1000}  # Simulate slow S3
# fail = {service = "dynamodb", error_code = 503}  # Simulate failures

# Run tests with faults
pytest tests/e2e/ -v

# See which calls were affected by faults
awsemu proxy calls --failed-only
```

## Project Structure

```
agentic-system/
├── orchestrator/
│   ├── lambda_function.py    # Orchestrator agent code
│   └── requirements.txt       # Dependencies
├── processor/
│   ├── lambda_function.py    # Processor agent code
│   └── requirements.txt
├── monitor/
│   ├── lambda_function.py    # Monitor agent code
│   └── requirements.txt
├── seeds/
│   └── agentic-orchestration.yaml  # AWS resources definition
├── tests/
│   ├── unit/
│   │   ├── test_orchestrator.py
│   │   ├── test_processor.py
│   │   └── test_monitor.py
│   ├── integration/
│   │   └── test_workflow.py
│   └── e2e/
│       └── test_fault_scenarios.py
├── fixtures/
│   └── test-data.json        # Test data referenced in seed
└── README.md                  # This file
```

## Extending the Example

### Add a 4th agent (Notifier)

1. Create `notifier/lambda_function.py`
2. Update `seeds/agentic-orchestration.yaml` to add the Lambda IAM role
3. Update `processor/lambda_function.py` to invoke notifier on completion
4. Add tests in `tests/integration/test_notifier.py`

### Use EventBridge instead of SQS

Replace SQS in the seed with EventBridge rules:

```yaml
events:
  rules:
    - name: processor-trigger
      event_pattern:
        source: ['orchestrator']
        detail-type: ['ProcessTask']
      targets:
        - lambda: agent-processor
```

Then update `orchestrator/lambda_function.py` to publish events:

```python
events = boto3.client('events')
events.put_events(
    Entries=[{
        'Source': 'orchestrator',
        'DetailType': 'ProcessTask',
        'Detail': json.dumps(task)
    }]
)
```

### Add error handling with DLQ

```yaml
sqs:
  queues:
    - name: orchestrator-tasks
      dlq: orchestrator-dlq
      max_receive: 3
```

Then in tests, verify messages go to DLQ on failure:

```python
def test_failed_job_goes_to_dlq():
    # Send malformed task
    sqs.send_message(QueueUrl=queue_url, MessageBody='invalid json')
    
    # Orchestrator should not process it
    lambda_client.invoke(FunctionName='agent-orchestrator')
    
    # Check DLQ has the message
    messages = sqs.receive_message(QueueUrl=dlq_url)
    assert len(messages['Messages']) == 1
```

## Debugging

### View all Lambda logs at once

```bash
awsemu logs --grep "agent" --raw | jq '.message'
```

### Check DynamoDB items in detail

```bash
awsemu ddb scan job-status --json | jq '.Items[] | select(.status.S == "failed")'
```

### Export proxy call trace for analysis

```bash
awsemu proxy calls --json > calls.json
# Then analyze with Python/Pandas/etc
```

### Reset everything and start fresh

```bash
awsemu reset --seed seeds/agentic-orchestration.yaml
```

## See Also

- [Agentic Architectures Guide](../../docs/agentic-architectures.md): More patterns and architectures
- [MCP Agents Guide](../../docs/agents.md): Using AI agents with awsemu
- [Proxy & Fault Injection](../../docs/proxy.md): Testing error scenarios
- [Services Reference](../../docs/services.md): Full API for each AWS service

## Next Steps

1. ✅ Understand the basic workflow by running `Quick Start`
2. ✅ Modify agent code and re-deploy with `awsemu lambda deploy`
3. ✅ Add more agents following the same pattern
4. ✅ Test with fault injection to ensure resilience
5. ✅ Deploy the same code to AWS using the [migration guide](../../docs/agentic-architectures.md#migration-to-aws)
