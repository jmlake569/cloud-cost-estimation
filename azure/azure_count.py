from azure.identity import DefaultAzureCredential
from azure.mgmt.resource import SubscriptionClient, ResourceManagementClient
from azure.mgmt.containerservice import ContainerServiceClient
from prettytable import PrettyTable

# List of Azure resource types of interest, with short names for matching
resource_types_of_interest = {
    'activityLogAlerts': 'Activity Log Alert',
    'disks': 'Virtual Machine Disk',
    'managedClusters': 'AKS Cluster',
    'registries': 'Container Registry',
    'serverFarms': 'App Service Plan',
    'sites': 'App Services',
    'SqlVirtualMachines': 'SQL Virtual Machine',
    'storageAccounts': 'Storage Account',
    'virtualMachines': 'Virtual Machine',
    'vaults': 'Key Vault',
    'networkInterfaces': 'Network Interface',
    'networkSecurityGroups': 'Network Security Group',
    'networkWatchers': 'Network Watcher',
    'snapshots': 'Disk Snapshot',
    'virtualNetworks': 'Virtual Network',
    'accounts': 'AIServices Account',
    'apioperations': 'API Management API Operations',
    'apis': 'API Management APIs',
    'backends': 'API Management Backends',
    'products': 'API Management Products',
    'service': 'API Management Service',
    'roleDefinitions': 'Access Control Role',
    'roleAssignments': 'Access Control Role Assignments',
    'guestUsers': 'Active Directory Guest Users',
    'components': 'App Insights Components',
    'functionApps': 'App Service Function',
    'containerImages': 'Container Image',
    'cosmosDB': 'CosmosDB Servers',
    'dnsZones': 'DNS Record Sets',
    'machineLearning': 'Machine Learning Workspace',
    'userAssignedIdentities': 'Managed Identity User Assigned Identity',
    'diagnosticSettings': 'Monitor Diagnostic Settings',
    'logProfiles': 'Monitor Log Profile',
    'logStorageAccounts': 'Monitor Log Storage Account',
    'scaling': 'Scaling',
    'mysqlFlexibleServers': 'MySQL Flexible Servers',
    'mysqlServers': 'MySQL Server',
    'applicationGateways': 'Network Application Gateway',
    'natGateways': 'Network NAT Gateway',
    'privateEndpoints': 'Network Private Endpoint',
    'routeTables': 'Network Route Table',
    'trafficManagerProfiles': 'Traffic Manager Profile',
    'postgresqlFlexibleServers': 'PostgreSQL Flexible Servers',
    'postgresqlServers': 'PostgreSQL Server',
    'recoveryServices': 'Recovery Services Vault',
    'redis': 'Redis Cache',
    'resourceGroups': 'Resource Group',
    'searchServices': 'Search Services',
    'sqlDatabases': 'SQL Database',
    'sqlServers': 'SQL Server',
    'blobContainers': 'Blob Container',
    'virtualMachineScaleSets': 'Virtual Machine Scale Sets',
    'virtualMachineImages': 'Virtual Machine Image',
    'virtualMachineSnapshots': 'Virtual Machine Snapshot'
}

# Initialize Azure credentials and clients
credential = DefaultAzureCredential()
subscription_client = SubscriptionClient(credential)

# List all subscriptions
subscriptions = [subs for subs in subscription_client.subscriptions.list()]

# Create a table to store subscription and total count data
total_per_subscription_table = PrettyTable()
total_per_subscription_table.field_names = [
    "Subscription Name", "Subscription ID", "Total Resources", "CREM Resources",
    "AKS Clusters", "AKS Nodes", "Blobs", "Azure VMs"
]

# Loop through each subscription
for subs in subscriptions:
    subscription_name = subs.display_name
    subscription_id = subs.subscription_id

    resource_client = ResourceManagementClient(credential, subscription_id)
    containerservice_client = ContainerServiceClient(credential, subscription_id)
    resources = list(resource_client.resources.list())

    # Count each resource type of interest
    resource_type_count = {resource_name: 0 for resource_name in resource_types_of_interest.values()}
    for resource in resources:
        resource_type_short_name = resource.type.split('/')[-1]
        if resource_type_short_name in resource_types_of_interest:
            resource_type_count[resource_types_of_interest[resource_type_short_name]] += 1

    aks_count = resource_type_count.get('AKS Cluster', 0)
    aks_nodes = 0
    try:
        aks_clusters = list(containerservice_client.managed_clusters.list())
        for cluster in aks_clusters:
            cluster_id = cluster.id
            cluster_id_parts = cluster_id.split('/')
            rg_index = None
            for i, part in enumerate(cluster_id_parts):
                if part.lower() == 'resourcegroups':
                    rg_index = i + 1
                    break
            if rg_index is None or rg_index >= len(cluster_id_parts):
                continue
            resource_group_name = cluster_id_parts[rg_index]

            try:
                pools = list(containerservice_client.agent_pools.list(resource_group_name, cluster.name))
                for pool in pools:
                    if hasattr(pool, "count") and pool.count is not None:
                        aks_nodes += pool.count
                    elif hasattr(pool, "current_node_count") and pool.current_node_count is not None:
                        aks_nodes += pool.current_node_count
                    elif hasattr(pool, "min_count") and pool.min_count is not None:
                        aks_nodes += pool.min_count
            except Exception:
                continue
    except Exception:
        pass

    crem_count = sum(resource_type_count.values())
    storage_count = resource_type_count.get('Storage Account', 0)
    vm_count = resource_type_count.get('Virtual Machine', 0)

    total_per_subscription_table.add_row([
        subscription_name, subscription_id, len(resources), crem_count,
        aks_count, aks_nodes, storage_count, vm_count
    ])

print(total_per_subscription_table)
