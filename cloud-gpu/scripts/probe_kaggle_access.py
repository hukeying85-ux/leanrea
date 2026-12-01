#!/usr/bin/env python3
"""Authenticated read-only Kaggle quota probe; never prints credentials or account IDs."""
import json
import os
from pathlib import Path
import sys


def main():
    if not os.environ.get('KAGGLE_API_TOKEN') and not (os.environ.get('KAGGLE_USERNAME') and os.environ.get('KAGGLE_KEY')):
        vault = Path.home() / '.gpu-relay/kaggle_token'
        if vault.is_file():
            value = vault.read_text().strip()
            if value.startswith('{'):
                try:
                    data = json.loads(value)
                    os.environ['KAGGLE_USERNAME'] = data['username']
                    os.environ['KAGGLE_KEY'] = data['key']
                except (ValueError, KeyError):
                    print('KAGGLE_PROBE invalid cached credential format')
                    return 2
            elif ':' in value and not value.startswith('KGAT_'):
                os.environ['KAGGLE_USERNAME'], os.environ['KAGGLE_KEY'] = value.split(':', 1)
            elif value:
                os.environ['KAGGLE_API_TOKEN'] = value
    if not os.environ.get('KAGGLE_API_TOKEN') and not (os.environ.get('KAGGLE_USERNAME') and os.environ.get('KAGGLE_KEY')):
        print('KAGGLE_PROBE no credentials available in this branch')
        return 2
    try:
        from kaggle.api.kaggle_api_extended import KaggleApi
        from kagglesdk.kernels.types.kernels_api_service import ApiGetAcceleratorQuotaStatisticsRequest
        api = KaggleApi()
        api.authenticate()
        with api.build_kaggle_client() as client:
            result = client.kernels.kernels_api_client.get_accelerator_quota_statistics(ApiGetAcceleratorQuotaStatisticsRequest())
        data = json.loads(str(result))
        # Only emit aggregate quota fields, not arbitrary server response data.
        clean = {k: {field: data.get(k, {}).get(field) for field in ('timeUsed', 'timeReserved', 'totalTimeAllowed')} for k in ('gpuQuota', 'tpuQuota')}
        clean['quotaRefreshTime'] = data.get('quotaRefreshTime')
        print('KAGGLE_PROBE quota=' + json.dumps(clean, sort_keys=True))
        return 0
    except Exception as exc:
        print('KAGGLE_PROBE request failed: ' + type(exc).__name__)
        return 1


if __name__ == '__main__':
    sys.exit(main())
