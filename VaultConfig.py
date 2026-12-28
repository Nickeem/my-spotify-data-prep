import hvac


class VaultConfig:
    def __init__(self, vault_url, vault_token, verify_tls=True):
        self.VAULT_CLIENT = hvac.Client(
            url=vault_url,
            token=vault_token,
            verify=verify_tls,
        )

    def get_secret(self, path, key, mount_point, **kwargs):
        # Pass default=<value> to return it when the key is missing instead of raising
        read_response = self.VAULT_CLIENT.secrets.kv.v2.read_secret_version(path=path, mount_point=mount_point)
        data = read_response['data']['data']
        if 'default' in kwargs:
            return data.get(key, kwargs['default'])
        return data[key]
    
    def update_secrets(self, path, values, mount_point):
        # Writes all values in one new secret version
        self.VAULT_CLIENT.secrets.kv.v2.patch(
            path=path,
            mount_point=mount_point,
            secret=values,
        )

