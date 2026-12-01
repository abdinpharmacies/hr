from channel_transport.channel_runtime import create_app as factory


def create_app():
    return factory('fastecommerce')
