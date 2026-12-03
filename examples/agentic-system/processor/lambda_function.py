"""
Processor Agent: Reads from S3, transforms data, writes results
"""
import boto3
import json
import os
from datetime import datetime

# Initialize AWS clients
s3 = boto3.client('s3')
sns = boto3.client('sns')
dynamodb = boto3.client('dynamodb')


def lambda_handler(event, context):
    """
    Main handler: processes data from S3
    """
    
    job_id = event.get('id')
    bucket = event.get('bucket')
    key = event.get('key')
    
    if not all([job_id, bucket, key]):
        raise ValueError(f'Missing required fields: job_id={job_id}, bucket={bucket}, key={key}')
    
    try:
        # Log start
        print(json.dumps({
            'agent': 'processor',
            'action': 'starting_processing',
            'job_id': job_id,
            'bucket': bucket,
            'key': key,
            'timestamp': datetime.now().isoformat()
        }))
        
        # Read object from S3
        obj = s3.get_object(Bucket=bucket, Key=key)
        data = json.loads(obj['Body'].read().decode('utf-8'))
        
        # Validate it's a list (for this example)
        if not isinstance(data, (list, dict)):
            raise ValueError(f'Expected list or dict, got {type(data).__name__}')
        
        # Transform data
        if isinstance(data, list):
            processed = [
                {
                    'value': item * 2 if isinstance(item, (int, float)) else item,
                    'processed_at': datetime.now().isoformat(),
                    'original': item
                }
                for item in data
            ]
        else:
            # If dict, double all numeric values
            processed = {}
            for k, v in data.items():
                processed[k] = v * 2 if isinstance(v, (int, float)) else v
            processed['processed_at'] = datetime.now().isoformat()
        
        # Determine output key
        output_key = f'processed/{job_id}/result.json'
        
        # Write result to S3
        s3.put_object(
            Bucket=bucket,
            Key=output_key,
            Body=json.dumps(processed, indent=2),
            ContentType='application/json',
            Metadata={
                'job-id': job_id,
                'processed-by': 'agent-processor',
                'original-key': key
            }
        )
        
        # Update job status in DynamoDB
        dynamodb.update_item(
            TableName='job-status',
            Key={'job-id': {'S': job_id}},
            UpdateExpression='SET #status = :status, output_key = :output_key, completed_at = :completed_at',
            ExpressionAttributeNames={'#status': 'status'},
            ExpressionAttributeValues={
                ':status': {'S': 'completed'},
                ':output_key': {'S': output_key},
                ':completed_at': {'N': str(int(datetime.now().timestamp()))}
            }
        )
        
        # Publish notification
        try:
            topic_arn = os.environ.get('SNS_TOPIC_ARN', 'arn:aws:sns:us-east-1:000000000000:processor-notifications')
            sns.publish(
                TopicArn=topic_arn,
                Subject=f'Processing Complete: {job_id}',
                Message=json.dumps({
                    'job_id': job_id,
                    'status': 'completed',
                    'output_key': output_key,
                    'input_items': len(processed) if isinstance(processed, list) else 1,
                    'timestamp': datetime.now().isoformat()
                })
            )
        except Exception as e:
            print(json.dumps({
                'agent': 'processor',
                'action': 'sns_notification_failed',
                'job_id': job_id,
                'error': str(e),
                'timestamp': datetime.now().isoformat()
            }))
            # Don't fail the whole job if SNS fails
        
        # Log success
        print(json.dumps({
            'agent': 'processor',
            'action': 'processing_complete',
            'job_id': job_id,
            'output_key': output_key,
            'items_processed': len(processed) if isinstance(processed, list) else 1,
            'status': 'success',
            'timestamp': datetime.now().isoformat()
        }))
        
        return {
            'statusCode': 200,
            'body': json.dumps({
                'job_id': job_id,
                'status': 'completed',
                'output_key': output_key
            })
        }
        
    except Exception as e:
        # Log error
        print(json.dumps({
            'agent': 'processor',
            'action': 'processing_failed',
            'job_id': job_id,
            'error': str(e),
            'error_type': type(e).__name__,
            'timestamp': datetime.now().isoformat()
        }))
        
        # Update status to failed
        try:
            dynamodb.update_item(
                TableName='job-status',
                Key={'job-id': {'S': job_id}},
                UpdateExpression='SET #status = :status, error_message = :error, failed_at = :failed_at',
                ExpressionAttributeNames={'#status': 'status'},
                ExpressionAttributeValues={
                    ':status': {'S': 'failed'},
                    ':error': {'S': str(e)},
                    ':failed_at': {'N': str(int(datetime.now().timestamp()))}
                }
            )
        except Exception as db_error:
            print(json.dumps({
                'agent': 'processor',
                'action': 'failed_to_update_status',
                'error': str(db_error),
                'timestamp': datetime.now().isoformat()
            }))
        
        raise
