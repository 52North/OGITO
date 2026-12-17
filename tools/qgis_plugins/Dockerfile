FROM camptocamp/qgis-server:3.44

USER root
COPY requirements.txt /tmp/ogito-requirements.txt
ENV PYTHONPATH=/opt/ogito-python:${PYTHONPATH}
RUN python3 -m pip install --no-cache-dir --target=/opt/ogito-python -r /tmp/ogito-requirements.txt \
    && install -d -o www-data -g www-data /var/lib/ogito/images \
    && a2enmod rewrite
COPY ogito.conf /etc/apache2/conf-enabled/ogito.conf
COPY ogito /var/www/plugins/ogito
USER www-data
