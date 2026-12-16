class ErroAsaas(Exception):
    pass


class ClienteAsaas:
    def __init__(self, api_key, base_url, transport=None):
        raise NotImplementedError
