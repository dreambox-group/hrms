#!/bin/bash
# Sets up a bench like Drea HR's production for CI: Frappe at the tag production runs, Dreambox's ERPNext
# fork and this HRMS checkout. Production has no payments or lending app on its site.
# DB=postgres (the default, like production on Neon) or DB=mariadb (the Patch Test: production's
# switch-image.sh also migrates the erp-demo site, which is on MariaDB).
# Keep the versions below in step with production (LOCAL-DEV.md, the image's labels).

set -e

DB=${DB:-postgres}
FRAPPE_REF=${FRAPPE_REF:-v16.50.0}
ERPNEXT_REPO=${ERPNEXT_REPO:-https://github.com/dreambox-group/erpnext}
ERPNEXT_BRANCH=${ERPNEXT_BRANCH:-fix/postgres-picklists-2026-11-24}

cd ~ || exit

sudo apt update
if [ "$DB" = "mariadb" ]; then
	sudo apt remove mysql-server mysql-client
	sudo apt install -y libcups2-dev redis-server mariadb-client libmariadb-dev
else
	sudo apt install -y libcups2-dev redis-server postgresql-client
fi

pip install frappe-bench

git clone https://github.com/frappe/frappe --branch "${FRAPPE_REF}" --depth 1
bench init --skip-assets --frappe-path ~/frappe --python "$(which python)" frappe-bench

mkdir ~/frappe-bench/sites/test_site
cp "${GITHUB_WORKSPACE}/.github/helper/site_config_${DB}.json" ~/frappe-bench/sites/test_site/site_config.json

if [ "$DB" = "mariadb" ]; then
	mariadb --host 127.0.0.1 --port 3306 -u root -proot -e "SET GLOBAL character_set_server = 'utf8mb4'"
	mariadb --host 127.0.0.1 --port 3306 -u root -proot -e "SET GLOBAL collation_server = 'utf8mb4_unicode_ci'"

	mariadb --host 127.0.0.1 --port 3306 -u root -proot -e "CREATE USER 'test_frappe'@'localhost' IDENTIFIED BY 'test_frappe'"
	mariadb --host 127.0.0.1 --port 3306 -u root -proot -e "CREATE DATABASE test_frappe"
	mariadb --host 127.0.0.1 --port 3306 -u root -proot -e "GRANT ALL PRIVILEGES ON \`test_frappe\`.* TO 'test_frappe'@'localhost'"

	mariadb --host 127.0.0.1 --port 3306 -u root -proot -e "FLUSH PRIVILEGES"
fi

install_whktml() {
	wget -O /tmp/wkhtmltox.tar.xz https://github.com/frappe/wkhtmltopdf/raw/master/wkhtmltox-0.12.3_linux-generic-amd64.tar.xz
	tar -xf /tmp/wkhtmltox.tar.xz -C /tmp
	sudo mv /tmp/wkhtmltox/bin/wkhtmltopdf /usr/local/bin/wkhtmltopdf
	sudo chmod o+x /usr/local/bin/wkhtmltopdf
}
install_whktml &

cd ~/frappe-bench || exit

sed -i 's/watch:/# watch:/g' Procfile
sed -i 's/schedule:/# schedule:/g' Procfile
sed -i 's/socketio:/# socketio:/g' Procfile
sed -i 's/redis_socketio:/# redis_socketio:/g' Procfile
# No worker while the site installs: on Postgres a job writing to a table while an install alters
# it deadlocks ("deadlock detected", CI 4 Dec 2026). It starts once the apps are in, below.
sed -i 's/^worker:/# worker:/g' Procfile

bench get-app "${ERPNEXT_REPO}" --branch "${ERPNEXT_BRANCH}"
bench get-app hrms "${GITHUB_WORKSPACE}"
bench setup requirements --dev

bench start &>> ~/frappe-bench/bench_start.log &
CI=Yes bench build --app frappe &
bench --site test_site reinstall --yes

bench --verbose --site test_site install-app hrms

bench worker 1>> ~/frappe-bench/logs/worker.log 2>> ~/frappe-bench/logs/worker.error.log &
