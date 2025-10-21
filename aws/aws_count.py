import boto3
import argparse
import boto3.session
import botocore
from prettytable import PrettyTable
from collections import defaultdict
from botocore.exceptions import ClientError
import sys

# Define global
target_resource_types = [
    "accessanalyzer:analyzer", "acm:certificate", "accountsettings:account-setting",
    "apigateway:domain-name", "apigateway:rest-api", "apigateway:stage",
    "apigatewayv2:domain-name", "apigatewayv2:http-api", "autoscaling:auto-scaling-group",
    "autoscaling:launch-configuration", "backup:agent", "backup:vault",
    "bedrock:custom-model", "bedrock:foundation-model", "bedrock:guardrail",
    "bedrock:imported-model", "bedrock:knowledge-base", "cloudformation:stack",
    "cloudfront:distribution", "cloudtrail:trail", "cloudwatch:alarm", "config:anomaly-monitor",
    "config:configuration-recorder", "dax:cluster", "dms:replication-instance", "docdb:cluster",
    "dynamodb:table", "ec2:connection", "ec2:dhcp-options", "ec2:egress-only-gateway", "ec2:endpoint",
    "ec2:image", "ec2:instance", "ec2:internet-gateway", "ec2:key-pair", "ec2:network-acl",
    "ec2:network-interface", "ec2:natgateway", "ec2:peering-connection", "ec2:reserved-instance",
    "ec2:route-table", "ec2:snapshot", "ec2:subnet", "ec2:security-group", "ec2:transit-gateway",
    "ec2:vpc", "ec2:vpn-gateway", "ec2:volume", "ecs:cluster", "ecs:container-instance",
    "ecs:service", "ecs:task-definition", "efs:file-system", "elasticache:cluster",
    "elasticache:replication-group", "elasticache:reserved-cache-node", "elasticbeanstalk:environment",
    "emr:cluster", "events:event-bus", "events:rule", "ecr:container-image", "ecr:repository",
    "firehose:delivery-stream", "glue:data-catalog", "glue:security-configuration",
    "guardduty:detector", "iam:account-authorization-details", "iam:oidc-provider",
    "iam:policy", "iam:role", "iam:saml-provider", "iam:server-certificate", "iam:user",
    "kinesis:stream", "kms:key", "lambda:function", "lambda:layer", "macie2:macie", "mq:broker",
    "neptune:db-cluster", "neptune:db-instance", "opensearchserverless:collection",
    "organizations:organization", "rds:cluster", "rds:event-subscription", "rds:instance",
    "rds:reserved-instance", "rds:secgrp", "rds:snapshot", "redshift:cluster",
    "redshift:cluster-parameter-group", "redshift:reserved-node", "route53:domain", "route53:hostedzone",
    "s3:bucket", "secretsmanager:secret", "securityhub:hub", "ses:identity", "shield:subscription",
    "ssm:instance-information", "ssm:parameter", "ssm:session", "storagegateway:file-share",
    "sqs:queue", "sns:topic", "wafv2:web-acl", "wellarchitected:workload", "workspaces:workspace"
]


def get_enabled_regions(service_name="ec2"):
    """
    Returns a list of regions that are enabled (opted-in) for the current account.
    This can be reused for any service (like EKS, ECS, etc.).
    """
    try:
        ec2 = boto3.client("ec2", region_name="us-east-1")  # required to specify region for this call
        all_regions = ec2.describe_regions(AllRegions=True)["Regions"]
        enabled = [
            r["RegionName"]
            for r in all_regions
            if r.get("OptInStatus") in ["opt-in-not-required", "opted-in"]
        ]
        return enabled
    except Exception as e:
        print(f"Error fetching enabled regions: {e}")
        return []

def get_eks_node_count(session):
    try:
        enabled_regions = get_enabled_regions()
        total_nodes = 0

        for region in enabled_regions:
            eks_client = session.client('eks', region_name=region)
            ec2_client = session.client('ec2', region_name=region)
            paginator = eks_client.get_paginator('list_clusters')

            for page in paginator.paginate():
                clusters = page.get('clusters', [])
                for cluster_name in clusters:
                    try:
                        # Get nodegroups
                        ng_response = eks_client.list_nodegroups(clusterName=cluster_name)
                        nodegroups = ng_response.get('nodegroups', [])
                        for ng in nodegroups:
                            ng_desc = eks_client.describe_nodegroup(clusterName=cluster_name, nodegroupName=ng)
                            asg_names = [asg['name'] for asg in ng_desc['nodegroup']['resources']['autoScalingGroups']]
                            
                            for asg_name in asg_names:
                                # Get number of EC2 instances in the Auto Scaling Group
                                asg_client = session.client('autoscaling', region_name=region)
                                asg_desc = asg_client.describe_auto_scaling_groups(AutoScalingGroupNames=[asg_name])
                                for asg in asg_desc['AutoScalingGroups']:
                                    total_nodes += len(asg['Instances'])
                    except Exception as e:
                        print(f"Error processing EKS cluster {cluster_name} in {region}: {e}")
                        continue
        return total_nodes
    except Exception as e:
        print(f"General error fetching EKS nodes: {e}")
        return 0
    except botocore.exceptions.ClientError as e:
        if e.response['Error']['Code'] == 'AccessDeniedException':
            print("Access denied to EKS service. Please check your permissions or your SCP.")
            return 0
        else:
            print(f"Client error fetching EKS nodes: {e}")
            return 0

def get_ecs_task_count(session):
    try:
        enabled_regions = get_enabled_regions("ecs")
        total_tasks = 0

        for region in enabled_regions:
            ecs_client = session.client('ecs', region_name=region)
            paginator = ecs_client.get_paginator('list_clusters')
            for page in paginator.paginate():
                clusters = page.get('clusterArns', [])
                for cluster_arn in clusters:
                    try:
                        task_arns = ecs_client.list_tasks(
                            cluster=cluster_arn,
                            desiredStatus='RUNNING'
                        ).get('taskArns', [])
                        total_tasks += len(task_arns)
                    except Exception as e:
                        print(f"Error listing tasks for ECS cluster {cluster_arn} in {region}: {e}")
                        continue

        return total_tasks

    except Exception as e:
        print(f"General error fetching ECS tasks: {e}")
        return 0

def get_s3_bucket_count(session, page_size=None):
    try:
        s3_client = session.client('s3')
        response = s3_client.list_buckets()
        buckets = response.get('Buckets', [])

        if page_size:
            # Simulate pagination if page_size is provided
            total = 0
            for i in range(0, len(buckets), page_size):
                page = buckets[i:i+page_size]
                total += len(page)
            return total
        else:
            return len(buckets)

    except Exception as e:
        print(f"Error fetching S3 buckets: {e}")
        return 0

def has_tag(instance, tagKey):
    return any(tag['Key'] == tagKey for tag in instance.get('Tags', []))

def get_ec2_instance_count(session):
    try:
        enabled_regions = get_enabled_regions("ec2")
        total_instances = 0
        total_k8s_instances = 0
        total_ecs_instances = 0

        for region in enabled_regions:
            try:
                ec2_client = session.client('ec2', region_name=region)
                paginator = ec2_client.get_paginator('describe_instances')
                for page in paginator.paginate():
                    reservations = page.get("Reservations", [])
                    for reservation in reservations:
                        instances = reservation.get("Instances", [])
                        for instance in instances:
                            if has_tag(instance, "aws:eks:cluster-name"):
                                total_k8s_instances += 1
                            elif has_tag(instance, "AmazonECSManaged"):
                                total_ecs_instances += 1
                            else:
                                total_instances += 1
            except Exception as e:
                print(f"Error fetching EC2 instances in region {region}: {e}")
                continue

        return total_instances, total_k8s_instances, total_ecs_instances

    except Exception as e:
        print(f"General error fetching EC2 instances: {e}")
        return 0

def has_service_in_Use(session, target_resource):
    try:
        rex = session.client('resource-explorer-2')
        indexes = rex.list_indexes().get("Indexes", [])
        if not indexes:
            return None  # Not enabled on the account
        paginator = rex.get_paginator('list_resources')
        all_resources = []
        for page in paginator.paginate():
            all_resources.extend(page['Resources'])
        filtered = sum(1 for r in all_resources if r["ResourceType"] in target_resource)
        if filtered == 0:
            return False
        return True, filtered
    except rex.exceptions.UnauthorizedException:
        return None
    except ClientError as e:
        return None

def get_resource_counts(session):
    try:
        rex = session.client('resource-explorer-2')
        indexes = rex.list_indexes().get("Indexes", [])
        if not indexes:
            return None  # Not enabled on the account
        paginator = rex.get_paginator('list_resources')
        all_resources = []
        for page in paginator.paginate():
            all_resources.extend(page['Resources'])
        total = len(all_resources)
        filtered = sum(1 for r in all_resources if r["ResourceType"] in target_resource_types)
        sts = session.client('sts')
        identity = sts.get_caller_identity()
        account_id = identity["Account"]
        arn = identity.get("Arn", "")
        account_user = arn.split(":user/")[-1] if ":user/" in arn else "Unknown"
        return account_user, account_id, total, filtered
    except rex.exceptions.UnauthorizedException:
        print("Not authorized for Resource Explorer.")
        return None
    except ClientError as e:
        print(f"Error listing resources: {e}")
        return None

def assume_role(account_id, role_name="OrganizationAccountAccessRole"):
    sts = boto3.client('sts')
    try:
        response = sts.assume_role(
            RoleArn=f"arn:aws:iam::{account_id}:role/{role_name}",
            RoleSessionName="CrossAccountSession"
        )
        creds = response['Credentials']
        return boto3.session.Session(
            aws_access_key_id=creds['AccessKeyId'],
            aws_secret_access_key=creds['SecretAccessKey'],
            aws_session_token=creds['SessionToken']
        )
    except Exception as e:
        print(f"Error assuming role in {account_id}: {e}")
        return None

def list_organization_accounts():
    org_client = boto3.client('organizations')
    accounts = []
    paginator = org_client.get_paginator('list_accounts')

    for page in paginator.paginate():
        accounts.extend(page['Accounts'])

    return accounts

def main():
    parser = argparse.ArgumentParser(description="Vision One CREM Resource count")
    parser.add_argument('--orgMode', action="store_true", help="All Accounts in Organization" )
    parser.add_argument('--role-name', default='OrganizationAccountAccessRole', help='Name of the role to be assumed')
    
    args = parser.parse_args()
    
    table = PrettyTable()
    table.field_names = ["AWS Account Name", "Account ID", "Total Resources", "CREM Resources", "Container Nodes", "Serverless Container", "Storage", "VMs"]

    table_account_Errors = PrettyTable()
    table_account_Errors.field_names = ["AWS Account Name", "Account ID", "Error"]

    if args.orgMode:
        print("AWS Organization ...")
        current_session = boto3.Session()
        current_account_id = current_session.client('sts').get_caller_identity()["Account"]
        accounts = list_organization_accounts()

        for account in accounts:
            total_instances = 0
            total_k8s_instances = 0
            total_ecs_instances = 0
            total_s3 = 0
            total_ecs_tasks = 0
            if account["Status"] != "ACTIVE":
                continue
            if(account["Id"] == current_account_id):
                session = boto3.Session() # The master account doesn't need to assume any role
            else:
                session = assume_role(account["Id"], args.role_name)
            if session:
                result = get_resource_counts(session)
                if result:
                    user, account_id, total, filtered = result
                    if has_service_in_Use(session, "ec2:instance"):
                        total_instances, total_k8s_instances, total_ecs_instances = get_ec2_instance_count(session)
                    if has_service_in_Use(session, "s3:bucket"):
                        valid, total_s3 = has_service_in_Use(session, "s3:bucket")
                    if has_service_in_Use(session, "ecs:cluster"):
                        total_ecs_tasks = get_ecs_task_count(session)
                    table.add_row([account["Name"], account_id, total, filtered, total_k8s_instances+total_ecs_instances, total_ecs_tasks, total_s3, total_instances])
                else:
                    table_account_Errors.add_row([account["Name"], account["Id"], "Resource Explorer is not enabled in the account"])
    else:
        print("Single AWS Account")
        session = boto3.Session()
        result = get_resource_counts(session)
        if result:
            user, account_id, total, filtered = result
            if has_service_in_Use(session, "ec2:instance"):
                total_instances, total_k8s_instances, total_ecs_instances = get_ec2_instance_count(session)
            if has_service_in_Use(session, "s3:bucket"):
                valid, total_s3 = has_service_in_Use(session, "s3:bucket")
            if has_service_in_Use(session, "ecs:cluster"):
                total_ecs_tasks = get_ecs_task_count(session)
            table.add_row([user, account_id, total, filtered, total_k8s_instances+total_ecs_instances, total_ecs_tasks, total_s3, total_instances])
        else:
            print("Resource Explorer is not enabled in the account")
            sys.exit(1)

    print("\n Complete List: ")
    print(table)
    if table_account_Errors.rowcount > 0:
        print("\n We can't process these accounts: ")
        print(table_account_Errors)

if __name__ == "__main__":
    main()