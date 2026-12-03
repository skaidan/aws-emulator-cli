#!/usr/bin/env python3
"""
Complete workflow example for the agentic orchestration system
Run with: awsemu exec -- python run_workflow.py
"""
import boto3
import json
import time
from datetime import datetime

# Initialize clients (will use emulator env vars set by awsemu)
s3 = boto3.client('s3')
sqs = boto3.client('sqs')
lambda_client = boto3.client('lambda')
dynamodb = boto3.client('dynamodb')


def main():
    print("\n" + "=" * 70)
    print("AGENTIC SYSTEM WORKFLOW EXAMPLE")
    print("=" * 70 + "\n")
    
    # Step 1: Create input data
    print("📝 Step 1: Creating input data...")
    input_data = {
        'numbers': [1, 2, 3, 4, 5],
        'metadata': {
            'batch_id': 'demo-001',
            'source': 'example'
        }
    }
    
    s3.put_object(
        Bucket='input-data',
        Key='demo-batch.json',
        Body=json.dumps(input_data, indent=2)
    )
    print(f"   ✓ Uploaded to s3://input-data/demo-batch.json\n")
    
    # Step 2: Send task to orchestrator queue
    print("📨 Step 2: Sending task to orchestrator...")
    queue_url = sqs.get_queue_url(QueueName='orchestrator-tasks')['QueueUrl']
    
    task = {
        'id': 'demo-job-001',
        'bucket': 'input-data',
        'key': 'demo-batch.json'
    }
    
    sqs.send_message(
        QueueUrl=queue_url,
        MessageBody=json.dumps(task)
    )
    print(f"   ✓ Sent task: {json.dumps(task, indent=4)}\n")
    
    # Step 3: Invoke orchestrator
    print("🚀 Step 3: Invoking Orchestrator Agent...")
    response = lambda_client.invoke(
        FunctionName='agent-orchestrator',
        InvocationType='RequestResponse'
    )
    
    if response['StatusCode'] == 200:
        print("   ✓ Orchestrator executed successfully\n")
    else:
        print(f"   ✗ Error: {response}\n")
        return
    
    # Step 4: Invoke processor
    print("⚙️  Step 4: Invoking Processor Agent...")
    response = lambda_client.invoke(
        FunctionName='agent-processor',
        InvocationType='RequestResponse',
        Payload=json.dumps(task)
    )
    
    if response['StatusCode'] == 200:
        print("   ✓ Processor executed successfully\n")
    else:
        print(f"   ✗ Error: {response}\n")
        return
    
    # Step 5: Check job status
    print("📊 Step 5: Checking job status in DynamoDB...")
    time.sleep(0.5)  # Give DynamoDB a moment
    
    item = dynamodb.get_item(
        TableName='job-status',
        Key={'job-id': {'S': 'demo-job-001'}}
    )
    
    if 'Item' in item:
        job = item['Item']
        print(f"   Job ID: {job['job-id']['S']}")
        print(f"   Status: {job['status']['S']}")
        
        if 'output_key' in job:
            print(f"   Output: {job['output_key']['S']}")
        if 'error_message' in job:
            print(f"   Error: {job['error_message']['S']}")
        print()
    
    # Step 6: Check processor output
    print("💾 Step 6: Retrieving processor output from S3...")
    try:
        output = s3.get_object(
            Bucket='input-data',
            Key='processed/demo-job-001/result.json'
        )
        result = json.loads(output['Body'].read())
        print(f"   ✓ Output file found")
        print(f"   Processed data ({len(result)} items):")
        for item in result:
            print(f"      - {item}")
        print()
    except Exception as e:
        print(f"   ⚠ Output not yet available: {e}\n")
    
    # Step 7: Invoke monitor
    print("🔍 Step 7: Invoking Monitor Agent...")
    response = lambda_client.invoke(
        FunctionName='agent-monitor',
        InvocationType='RequestResponse',
        Payload=json.dumps({'event_type': 'health_check'})
    )
    
    if response['StatusCode'] == 200:
        print("   ✓ Monitor executed successfully")
        body = response['Payload'].read()
        if body:
            monitor_result = json.loads(body)
            print(f"   Results: {monitor_result}\n")
    
    # Step 8: Summary
    print("=" * 70)
    print("✅ WORKFLOW COMPLETE!")
    print("=" * 70)
    print("\nWhat happened:")
    print("1. ✓ Input data was stored in S3")
    print("2. ✓ Task was queued in SQS")
    print("3. ✓ Orchestrator routed the task")
    print("4. ✓ Processor transformed the data")
    print("5. ✓ Job status was tracked in DynamoDB")
    print("6. ✓ Results were stored back in S3")
    print("7. ✓ Monitor audited and published metrics")
    
    print("\nNext steps:")
    print("  • View logs: awsemu logs -f")
    print("  • Check S3 contents: awsemu s3 ls processing-output/")
    print("  • Query job status: awsemu ddb query job-status --pk demo-job-001")
    print("  • Run tests: pytest tests/ -v")
    print("  • Enable proxy for debugging: awsemu proxy start -d --bodies")
    print()


if __name__ == '__main__':
    main()
