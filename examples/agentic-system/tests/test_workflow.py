"""
Integration tests for the agentic orchestration system
Run with: awsemu exec -- pytest tests/integration/test_workflow.py -v
"""
import boto3
import json
import time
import pytest
from datetime import datetime


@pytest.fixture
def aws_clients():
    """Get AWS clients pointing to emulator"""
    return {
        's3': boto3.client('s3', endpoint_url='http://127.0.0.1:9297'),
        'sqs': boto3.client('sqs', endpoint_url='http://127.0.0.1:9297'),
        'lambda': boto3.client('lambda', endpoint_url='http://127.0.0.1:9297'),
        'dynamodb': boto3.client('dynamodb', endpoint_url='http://127.0.0.1:9297'),
        'sns': boto3.client('sns', endpoint_url='http://127.0.0.1:9297'),
    }


class TestOrchestrationWorkflow:
    """Test the full 3-agent orchestration workflow"""
    
    def test_orchestrator_routes_task_to_processor(self, aws_clients):
        """
        Scenario:
        1. Send task to orchestrator queue
        2. Invoke orchestrator
        3. Verify job status created in DynamoDB
        """
        s3 = aws_clients['s3']
        sqs = aws_clients['sqs']
        lambda_client = aws_clients['lambda']
        dynamodb = aws_clients['dynamodb']
        
        # Prepare test data
        test_data = [10, 20, 30]
        s3.put_object(
            Bucket='input-data',
            Key='test-task.json',
            Body=json.dumps(test_data)
        )
        
        # Send task to SQS
        queue_url = sqs.get_queue_url(QueueName='orchestrator-tasks')['QueueUrl']
        sqs.send_message(
            QueueUrl=queue_url,
            MessageBody=json.dumps({
                'id': 'test-001',
                'bucket': 'input-data',
                'key': 'test-task.json'
            })
        )
        
        # Invoke orchestrator
        response = lambda_client.invoke(
            FunctionName='agent-orchestrator',
            InvocationType='RequestResponse'
        )
        
        # Verify invocation succeeded
        assert response['StatusCode'] == 200
        
        # Verify job status was created
        job = dynamodb.get_item(
            TableName='job-status',
            Key={'job-id': {'S': 'test-001'}}
        )
        
        assert 'Item' in job
        assert job['Item']['status']['S'] == 'processing'
        assert job['Item']['bucket']['S'] == 'input-data'
        assert job['Item']['key']['S'] == 'test-task.json'
    
    def test_processor_transforms_data_correctly(self, aws_clients):
        """
        Scenario:
        1. Create input data in S3
        2. Invoke processor directly
        3. Verify output is in S3 and correctly transformed
        """
        s3 = aws_clients['s3']
        lambda_client = aws_clients['lambda']
        
        # Create input
        input_data = [1, 2, 3, 4, 5]
        s3.put_object(
            Bucket='input-data',
            Key='processor-test.json',
            Body=json.dumps(input_data)
        )
        
        # Invoke processor
        response = lambda_client.invoke(
            FunctionName='agent-processor',
            InvocationType='RequestResponse',
            Payload=json.dumps({
                'id': 'proc-test-001',
                'bucket': 'input-data',
                'key': 'processor-test.json'
            })
        )
        
        assert response['StatusCode'] == 200
        
        # Verify output file exists
        output = s3.get_object(
            Bucket='input-data',
            Key='processed/proc-test-001/result.json'
        )
        
        result = json.loads(output['Body'].read())
        
        # Verify transformation (should be doubled)
        assert len(result) == 5
        assert result[0]['value'] == 2  # 1 * 2
        assert result[1]['value'] == 4  # 2 * 2
        assert result[4]['value'] == 10  # 5 * 2
        assert 'processed_at' in result[0]
    
    def test_processor_handles_dict_input(self, aws_clients):
        """
        Processor should also handle dict/object inputs
        """
        s3 = aws_clients['s3']
        lambda_client = aws_clients['lambda']
        
        # Create dict input
        input_data = {'count': 5, 'multiplier': 2, 'name': 'test'}
        s3.put_object(
            Bucket='input-data',
            Key='dict-test.json',
            Body=json.dumps(input_data)
        )
        
        # Invoke processor
        response = lambda_client.invoke(
            FunctionName='agent-processor',
            InvocationType='RequestResponse',
            Payload=json.dumps({
                'id': 'dict-test-001',
                'bucket': 'input-data',
                'key': 'dict-test.json'
            })
        )
        
        assert response['StatusCode'] == 200
        
        # Verify output
        output = s3.get_object(
            Bucket='input-data',
            Key='processed/dict-test-001/result.json'
        )
        
        result = json.loads(output['Body'].read())
        assert result['count'] == 10  # 5 * 2
        assert result['multiplier'] == 4  # 2 * 2
        assert result['name'] == 'test'  # String unchanged
        assert 'processed_at' in result
    
    def test_processor_updates_job_status_on_completion(self, aws_clients):
        """
        Processor should update DynamoDB status to 'completed'
        """
        s3 = aws_clients['s3']
        lambda_client = aws_clients['lambda']
        dynamodb = aws_clients['dynamodb']
        
        # Create input
        s3.put_object(
            Bucket='input-data',
            Key='status-test.json',
            Body=json.dumps([1, 2, 3])
        )
        
        # Create initial status entry (orchestrator would do this)
        dynamodb.put_item(
            TableName='job-status',
            Item={
                'job-id': {'S': 'status-test-001'},
                'timestamp': {'N': str(int(datetime.now().timestamp()))},
                'status': {'S': 'processing'},
            }
        )
        
        # Invoke processor
        lambda_client.invoke(
            FunctionName='agent-processor',
            InvocationType='RequestResponse',
            Payload=json.dumps({
                'id': 'status-test-001',
                'bucket': 'input-data',
                'key': 'status-test.json'
            })
        )
        
        # Verify status updated to completed
        job = dynamodb.get_item(
            TableName='job-status',
            Key={'job-id': {'S': 'status-test-001'}}
        )
        
        assert job['Item']['status']['S'] == 'completed'
        assert 'output_key' in job['Item']
        assert 'completed_at' in job['Item']
    
    def test_processor_handles_missing_s3_object(self, aws_clients):
        """
        Processor should fail gracefully when S3 object doesn't exist
        """
        lambda_client = aws_clients['lambda']
        dynamodb = aws_clients['dynamodb']
        
        # Create initial status
        dynamodb.put_item(
            TableName='job-status',
            Item={
                'job-id': {'S': 'missing-file-001'},
                'timestamp': {'N': str(int(datetime.now().timestamp()))},
                'status': {'S': 'processing'},
            }
        )
        
        # Try to process non-existent file
        response = lambda_client.invoke(
            FunctionName='agent-processor',
            InvocationType='RequestResponse',
            Payload=json.dumps({
                'id': 'missing-file-001',
                'bucket': 'input-data',
                'key': 'nonexistent.json'
            })
        )
        
        # Should have an error
        assert 'FunctionError' in response or response['StatusCode'] != 200
        
        # Status should be updated to failed
        job = dynamodb.get_item(
            TableName='job-status',
            Key={'job-id': {'S': 'missing-file-001'}}
        )
        
        assert job['Item']['status']['S'] == 'failed'
        assert 'error_message' in job['Item']
    
    def test_monitor_counts_metrics(self, aws_clients):
        """
        Monitor should be able to count completed jobs and calculate metrics
        """
        lambda_client = aws_clients['lambda']
        dynamodb = aws_clients['dynamodb']
        
        # Create some completed jobs
        for i in range(3):
            dynamodb.put_item(
                TableName='job-status',
                Item={
                    'job-id': {'S': f'metric-job-{i}'},
                    'timestamp': {'N': str(int(datetime.now().timestamp()))},
                    'status': {'S': 'completed'},
                }
            )
        
        # Invoke monitor
        response = lambda_client.invoke(
            FunctionName='agent-monitor',
            InvocationType='RequestResponse',
            Payload=json.dumps({'event_type': 'health_check'})
        )
        
        assert response['StatusCode'] == 200
        
        # Verify it ran without errors
        body = json.loads(response.get('Payload', b'{}').read())
        # Monitor returns results dict
