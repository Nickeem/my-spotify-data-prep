'''Reads the settings in config.ini. See config.example.ini for the available settings.'''
import configparser


class Config:
    def __init__(self, config_file):
        self.parser = configparser.ConfigParser()
        self.parser.read(config_file)

    def get_config_value(self, section, key):
        return self.parser.get(section, key)

    def get_verify_tls(self):
        '''Returns True (default), False, or the path to a CA certificate file.'''
        value = self.parser.get('Vault', 'verify_tls', fallback='true').strip()
        return {'true': True, 'false': False}.get(value.lower(), value)

    def get_record_ids(self, known_ids):
        '''Returns the record IDs in the optional [PocketBase_Records] section, as {stat label: record ID}.'''
        if not self.parser.has_section('PocketBase_Records'):
            return {}
        record_ids = dict(self.parser.items('PocketBase_Records'))
        unknown = set(record_ids) - set(known_ids)
        if unknown:
            raise ValueError(f"Unknown stats in [PocketBase_Records]: {', '.join(sorted(unknown))}")
        return record_ids
