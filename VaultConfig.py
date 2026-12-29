'''Reads and writes secrets in a HashiCorp Vault KV version 2 secrets engine.'''
import hvac


class VaultConfig:
    def __init__(self, vault_url, vault_token, verify_tls=True):
        self.client = hvac.Client(url=vault_url, token=vault_token, verify=verify_tls)

    def get_secret(self, path, key, mount_point, **kwargs):
        '''Returns one value of a secret. Pass default=<value> to return it when the key is missing.'''
        response = self.client.secrets.kv.v2.read_secret_version(path=path, mount_point=mount_point)
        data = response['data']['data']
        if 'default' in kwargs:
            return data.get(key, kwargs['default'])
        return data[key]

    def update_secrets(self, path, values, mount_point):
        '''Saves all values in one new version of the secret, keeping its other keys.'''
        self.client.secrets.kv.v2.patch(path=path, mount_point=mount_point, secret=values)
