"""
Orchestrator Agent: Routes tasks to processors and tracks job status
"""
import boto3
import json
import os
from datetime import datetime

# Initialize AWS clients
sqs = boto3.client('sqs')
lambda_client = boto3.client('lambda')
dynamodb = boto3.client('dynamodb')


def lambda_handler(event, context):
    """
    Main handler: receives tasks from SQS, invokes processor, tracks status
    """
    
    queue_url = sqs.get_queue_url(QueueName='orchestrator-tasks')['QueueUrl']
    
    # Receive up to 10 tasks
    response = sqs.receive_message(
        QueueUrl=queue_url,
        MaxNumberOfMessages=10,
        WaitTimeSeconds=1
    )
    
    messages = response.get('Messages', [])
    
    if not messages:
        return {
            'statusCode': 200,
            'body': json.dumps({'message': 'No messages in queue', 'processed': 0})
        }
    
    processed_count = 0
    
    for msg in messages:
        try:
            task = json.loads(msg['Body'])
            job_id = task['id']
            
            # Log
            print(json.dumps({
                'agent': 'orchestrator',
                'action': 'processing_task',
                'job_id': job_id,
                'timestamp': datetime.now().isoformat()
            }))
            
            # Store job in DynamoDB with initial status
            dynamodb.put_item(
                TableName='job-status',
                Item={
                    'job-id': {'S': job_id},
                    'timestamp': {'N': str(int(datetime.now().timestamp()))},
                    'status': {'S': 'processing'},
                    'bucket': {'S': task.get('bucket', '')},
                    'key': {'S': task.get('key', '')},
                    'created_by': {'S': 'orchestrator'},
                }
            )
            
            # Invoke processor Lambda asynchronously
            lambda_client.invoke(
                FunctionName='agent-processor',
                InvocationType='Event',  # Asynchronous
                Payload=json.dumps(task)
            )
            
            # Notify monitor of new task
            lambda_client.invoke(
                FunctionName='agent-monitor',
                InvocationType='Event',
                Payload=json.dumps({
                    'event_type': 'processing_started',
                    'job_id': job_id,
                    'timestamp': datetime.now().isoformat()
                })
            )
            
            # Delete message from queue (acknowledged)
            sqs.delete_message(
                QueueUrl=queue_url,
                ReceiptHandle=msg['ReceiptHandle']
            )
            
            processed_count += 1
            
            print(json.dumps({
                'agent': 'orchestrator',
                'action': 'task_routed',
                'job_id': job_id,
                'status': 'success',
                'timestamp': datetime.now().isoformat()
            }))
            
        except json.JSONDecodeError as e:
            print(json.dumps({
                'agent': 'orchestrator',
                'action': 'invalid_message',
                'error': str(e),
                'timestamp': datetime.now().isoformat()
            }))
            # Dead letter or skip
            sqs.delete_message(
                QueueUrl=queue_url,
                ReceiptHandle=msg['ReceiptHandle']
            )
        except Exception as e:
            print(json.dumps({
                'agent': 'orchestrator',
                'action': 'error',
                'error': str(e),
                'timestamp': datetime.now().isoformat()
            }))
            # Leave in queue for retry
            raise
    
    return {
        'statusCode': 200,
        'body': json.dumps({
            'message': 'Orchestration complete',
            'processed': processed_count
        })
    }
