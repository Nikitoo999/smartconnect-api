bind = "unix:/run/smartconnect/gunicorn.sock"
workers = 2
timeout = 30
graceful_timeout = 30
umask = 0o007
accesslog = None
errorlog = "-"
loglevel = "warning"
