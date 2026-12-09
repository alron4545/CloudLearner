"""One shared Azure sign-in for the whole app.

DefaultAzureCredential uses the app's managed identity in Azure (AZURE_CLIENT_ID
says which one) and your `az login` session on your laptop. Sharing one
credential means the access token is fetched once and reused until it expires.
"""

from __future__ import annotations

import os
from functools import lru_cache


@lru_cache(maxsize=1)
def credential():
    from azure.identity import DefaultAzureCredential

    return DefaultAzureCredential(managed_identity_client_id=os.environ.get("AZURE_CLIENT_ID"))


def table_client(endpoint: str, table_name: str):
    """Return a client for one table, creating the table the first time."""
    from azure.data.tables import TableServiceClient

    service = TableServiceClient(endpoint=endpoint, credential=credential())
    service.create_table_if_not_exists(table_name)
    return service.get_table_client(table_name)
