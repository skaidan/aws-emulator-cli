"""
Monitor Agent: Audits logs, cleans up temporary files, publishes metrics
"""
import boto3
import json
import os
from datetime import datetime, timedelta

# Initialize AWS clients
logs = boto3.client('logs')
cloudwatch = boto3.client('cloudwatch')
s3 = boto3.client('s3')
dynamodb = boto3.client('dynamodb')


def lambda_handler(event, context):
    """
    Main handler: monitors system health, cleanup, and metrics
    """
    
    print(json.dumps({
        'agent': 'monitor',
        'action': 'starting_monitoring',
        'timestamp': datetime.now().isoformat()
    }))
    
    results = {
        'errors_found': 0,
        'files_cleaned': 0,
        'metrics_published': 0
    }
    
    try:
        # 1. Check for errors in processor logs
        results['errors_found'] = check_logs_for_errors()
        
        # 2. Clean up old temporary files
        results['files_cleaned'] = cleanup_old_files()
        
        # 3. Publish metrics
        results['metrics_published'] = publish_metrics(results['errors_found'])
        
        # 4. Check for failed jobs and alert
        failed_jobs = check_failed_jobs()
        if failed_jobs:
            print(json.dumps({
                'agent': 'monitor',
                'action': 'failed_jobs_detected',
                'count': len(failed_jobs),
                'job_ids': failed_jobs[:5],  # First 5
                'timestamp': datetime.now().isoformat()
            }))
        
        print(json.dumps({
            'agent': 'monitor',
            'action': 'monitoring_complete',
            'results': results,
            'timestamp': datetime.now().isoformat()
        }))
        
        return {
            'statusCode': 200,
            'body': json.dumps(results)
        }
        
    except Exception as e:
        print(json.dumps({
            'agent': 'monitor',
            'action': 'monitoring_failed',
            'error': str(e),
            'error_type': type(e).__name__,
            'timestamp': datetime.now().isoformat()
        }))
        raise


def check_logs_for_errors():
    """
    Scan CloudWatch logs for ERROR entries in processor logs
    Returns count of errors found in the last hour
    """
    try:
        log_group = '/aws/lambda/agent-processor'
        
        # Look back 1 hour
        start_time = int((datetime.now() - timedelta(hours=1)).timestamp() * 1000)
        
        response = logs.filter_log_events(
            logGroupName=log_group,
            startTime=start_time,
            filterPattern='ERROR'
        )
        
        error_count = len(response.get('events', []))
        
        if error_count > 0:
            print(json.dumps({
                'agent': 'monitor',
                'action': 'errors_detected',
                'log_group': log_group,
                'error_count': error_count,
                'timestamp': datetime.now().isoformat()
            }))
        
        return error_count
        
    except Exception as e:
        print(json.dumps({
            'agent': 'monitor',
            'action': 'log_check_failed',
            'error': str(e),
            'timestamp': datetime.now().isoformat()
        }))
        return 0


def cleanup_old_files():
    """
    Remove files from S3 that are older than 24 hours in temp/ prefixes
    Returns count of files deleted
    """
    try:
        bucket = 'archives'
        prefix = 'temp/'
        deleted_count = 0
        
        # List all objects with temp/ prefix
        paginator = s3.get_paginator('list_objects_v2')
        
        for page in paginator.paginate(Bucket=bucket, Prefix=prefix):
            for obj in page.get('Contents', []):
                # Calculate age
                last_modified = obj['LastModified']
                age = datetime.now(last_modified.tzinfo) - last_modified
                
                # Delete if older than 24 hours
                if age > timedelta(hours=24):
                    s3.delete_object(Bucket=bucket, Key=obj['Key'])
                    deleted_count += 1
                    
                    print(json.dumps({
                        'agent': 'monitor',
                        'action': 'file_deleted',
                        'bucket': bucket,
                        'key': obj['Key'],
                        'age_hours': age.total_seconds() / 3600,
                        'timestamp': datetime.now().isoformat()
                    }))
        
        return deleted_count
        
    except Exception as e:
        print(json.dumps({
            'agent': 'monitor',
            'action': 'cleanup_failed',
            'error': str(e),
            'timestamp': datetime.now().isoformat()
        }))
        return 0


def publish_metrics(error_count):
    """
    Publish custom metrics to CloudWatch
    Returns count of metrics published
    """
    try:
        metrics = []
        
        # Count completed jobs (last hour)
        completed_jobs = count_completed_jobs()
        metrics.append({
            'MetricName': 'CompletedJobs',
            'Value': completed_jobs,
            'Unit': 'Count',
            'Timestamp': datetime.now()
        })
        
        # Error rate
        if completed_jobs > 0:
            error_rate = (error_count / completed_jobs) * 100
        else:
            error_rate = 0
        
        metrics.append({
            'MetricName': 'ErrorRate',
            'Value': error_rate,
            'Unit': 'Percent',
            'Timestamp': datetime.now()
        })
        
        # Publish all metrics
        if metrics:
            cloudwatch.put_metric_data(
                Namespace='AwsEmulatorAgents',
                MetricData=metrics
            )
        
        print(json.dumps({
            'agent': 'monitor',
            'action': 'metrics_published',
            'count': len(metrics),
            'error_rate': error_rate,
            'timestamp': datetime.now().isoformat()
        }))
        
        return len(metrics)
        
    except Exception as e:
        print(json.dumps({
            'agent': 'monitor',
            'action': 'metrics_publication_failed',
            'error': str(e),
            'timestamp': datetime.now().isoformat()
        }))
        return 0


def count_completed_jobs():
    """
    Count jobs that completed in the last hour
    """
    try:
        one_hour_ago = int((datetime.now() - timedelta(hours=1)).timestamp())
        
        response = dynamodb.scan(
            TableName='job-status',
            FilterExpression='#status = :status AND #timestamp > :one_hour_ago',
            ExpressionAttributeNames={
                '#status': 'status',
                '#timestamp': 'timestamp'
            },
            ExpressionAttributeValues={
                ':status': {'S': 'completed'},
                ':one_hour_ago': {'N': str(one_hour_ago)}
            },
            Select='COUNT'
        )
        
        return response.get('Count', 0)
        
    except Exception as e:
        print(json.dumps({
            'agent': 'monitor',
            'action': 'count_jobs_failed',
            'error': str(e),
            'timestamp': datetime.now().isoformat()
        }))
        return 0


def check_failed_jobs():
    """
    Find jobs that failed in the last hour
    Returns list of failed job IDs
    """
    try:
        one_hour_ago = int((datetime.now() - timedelta(hours=1)).timestamp())
        
        response = dynamodb.scan(
            TableName='job-status',
            FilterExpression='#status = :status AND #timestamp > :one_hour_ago',
            ExpressionAttributeNames={
                '#status': 'status',
                '#timestamp': 'timestamp'
            },
            ExpressionAttributeValues={
                ':status': {'S': 'failed'},
                ':one_hour_ago': {'N': str(one_hour_ago)}
            },
            ProjectionExpression='job-id'
        )
        
        failed_job_ids = [item['job-id']['S'] for item in response.get('Items', [])]
        
        return failed_job_ids
        
    except Exception as e:
        print(json.dumps({
            'agent': 'monitor',
            'action': 'check_failed_jobs_failed',
            'error': str(e),
            'timestamp': datetime.now().isoformat()
        }))
        return []
