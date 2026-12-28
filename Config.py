import configparser


class Config:
    def __init__(self, config_file):
        self.CONFIG_FILE = config_file  # Path to the ini config file

    def get_config_value(self, section, key):
        config = configparser.ConfigParser()
        config.read(self.CONFIG_FILE)
        return config.get(section, key)

    def get_verify_tls(self):
        # verify_tls can be true (default), false, or the path to a CA certificate file
        config = configparser.ConfigParser()
        config.read(self.CONFIG_FILE)
        value = config.get('Vault', 'verify_tls', fallback='true').strip()
        return {'true': True, 'false': False}.get(value.lower(), value)

    def get_record_ids(self, known_ids):
        # Optional [PocketBase_Records] section: <stat name> = <record id>
        config = configparser.ConfigParser()
        config.read(self.CONFIG_FILE)
        if not config.has_section('PocketBase_Records'):
            return {}
        record_ids = dict(config.items('PocketBase_Records'))
        unknown = set(record_ids) - set(known_ids)
        if unknown:
            raise ValueError(f"Unknown stats in [PocketBase_Records]: {', '.join(sorted(unknown))}")
        return record_ids

    def set_config_value(self, section, key, value):
        config = configparser.ConfigParser()
        config.read(self.CONFIG_FILE)