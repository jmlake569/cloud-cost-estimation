from google.cloud import asset_v1
from google.cloud import resourcemanager_v3
from prettytable import PrettyTable

# List of resource types to filter (CREM resources)
crem_resources = [
    "alloydb.googleapis.com/Cluster",
    "apigateway.googleapis.com/Api",
    "apigateway.googleapis.com/ApiConfig",
    "apigateway.googleapis.com/Gateway",
    "apigee.googleapis.com/Instance",
    "artifactregistry.googleapis.com/DockerImage",
    "artifactregistry.googleapis.com/Repository",
    "bigquery.googleapis.com/Dataset",
    "bigquery.googleapis.com/Table",
    "bigtableadmin.googleapis.com/Instance",
    "certificatemanager.googleapis.com/Certificate",
    "dns.googleapis.com/ManagedZone",
    "dns.googleapis.com/Policy",
    "cloudfunctions.googleapis.com/Function",
    "iam.googleapis.com/Role",
    "iam.googleapis.com/ServiceAccount",
    "cloudkms.googleapis.com/KeyRing",
    "logging.googleapis.com/LogSink",
    "logging.googleapis.com/LogMetric",
    "monitoring.googleapis.com/AlertPolicy",
    "sqladmin.googleapis.com/Instance",
    "storage.googleapis.com/Bucket",
    "compute.googleapis.com/Network",
    "compute.googleapis.com/Subnetwork",
    "compute.googleapis.com/Firewall",
    "compute.googleapis.com/Image",
    "compute.googleapis.com/InstanceGroup",
    "compute.googleapis.com/Disk",
    "compute.googleapis.com/Instance",
    "dataproc.googleapis.com/Cluster",
    "file.googleapis.com/Instance",
    "firestore.googleapis.com/Database",
    "container.googleapis.com/Cluster",
    "memcache.googleapis.com/Instance",
    "redis.googleapis.com/Cluster",
    "redis.googleapis.com/Instance",
    "pubsub.googleapis.com/Topic",
    "spanner.googleapis.com/Instance",
    "aiplatform.googleapis.com/Model",
]

# Treat these states as "countable/enabled-like" to avoid undercounting Total
ENABLED_LIKE_STATES = {None, "", "ENABLED", "ACTIVE", "READY", "RUNNING", "AVAILABLE"}

def get_project_name(project_id):
    client = resourcemanager_v3.ProjectsClient()
    try:
        project = client.get_project(name=f"projects/{project_id}")
        return project.display_name or project_id
    except Exception as e:
        print(f"Error fetching project name for {project_id}: {str(e)}")
        return project_id

def count_gcp_resources(project_id):
    # 🔹 minimal extra: resolve project NUMBER for the CAI scope
    rm_client = resourcemanager_v3.ProjectsClient()
    try:
        p = rm_client.get_project(name=f"projects/{project_id}")
        project_number = p.name.split("/")[1]  # "projects/123..." -> "123..."
    except Exception as e:
        print(f"Warning: couldn't resolve project number for {project_id}: {e}")
        project_number = project_id  # fallback; may 403 if not actually a number

    scope = f"projects/{project_number}"
    client = asset_v1.AssetServiceClient()

    filtered_counts = {}                # counts per full asset_type
    total_enabled_like_resources = 0
    gke_workers = 0                     # 🔹 now counted in the same pass

    try:
        # Optional perf tweak: request={"scope": scope, "page_size": 500}
        iterable = client.search_all_resources(request={"scope": scope})

        for resource in iterable:
            rtype = resource.asset_type
            rstate = getattr(resource, "state", None)
            is_enabled_like = rstate in ENABLED_LIKE_STATES

            # Total (enabled-like)
            if is_enabled_like:
                total_enabled_like_resources += 1

            # CREM (enabled-like)
            if is_enabled_like and rtype in crem_resources:
                filtered_counts[rtype] = filtered_counts.get(rtype, 0) + 1

            # 🔹 GKE workers: GCE instances with GKE labels
            if rtype == "compute.googleapis.com/Instance":
                labels = getattr(resource, "labels", {}) or {}
                if "goog-gke-node" in labels or any(k.startswith("kubernetes-io-cluster-") for k in labels):
                    gke_workers += 1

        project_name = get_project_name(project_id)

        bucket_count = filtered_counts.get("storage.googleapis.com/Bucket", 0)
        ce_instances = filtered_counts.get("compute.googleapis.com/Instance", 0)
        total_filtered = sum(filtered_counts.values())

        return [
            project_name,
            project_id,
            total_enabled_like_resources,
            total_filtered,
            gke_workers,   # workers, not clusters
            bucket_count,
            ce_instances,
        ]
    except Exception as e:
        print(f"Error ({project_id}): {str(e)}")

def list_projects():
    client = resourcemanager_v3.ProjectsClient()
    request = resourcemanager_v3.SearchProjectsRequest()
    print("Listing accessible projects with your credentials...\n")

    table = PrettyTable()
    table.field_names = [
        "Project Name",
        "Project ID",
        "Total Resources",
        "CREM Resources",
        "GKE Workers",
        "Buckets",
        "Instances",
    ]

    for project in client.search_projects(request=request):
        row = count_gcp_resources(project.project_id)
        if row:
            table.add_row(row)

    print(table)

if __name__ == "__main__":
    list_projects()