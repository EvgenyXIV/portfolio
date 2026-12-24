#!/bin/bash
# Файл для инициализации и запуска Django приложения в Docker контейнере

set -e  # Прерывать скрипт при первой ошибке

# Функция ожидания PostgreSQL
wait_for_postgres() {                           # Функция ожидания PostgreSQL.
    if [[ "$DATABASE" == "postgres" ]]; then    # Если база данных PostgreSQL,
        echo "Ожидание PostgreSQL..."           # то выводится сообщение.
        # Пока не подключится к postgresql-client, идёт цикл. с паузой 1 сек.
        while ! pg_isready -h "$SQL_HOST" -p "${SQL_PORT:-5432}" -U "$SQL_USER"; do
            echo "Ожидание PostgreSQL..."  
            echo "POSTGRES_HOST: $SQL_HOST, POSTGRES_PORT: $SQL_PORT"     
            sleep 1
        done
        echo "POSTGRES_HOST: $SQL_HOST, POSTGRES_PORT: $SQL_PORT"         
        echo "PostgreSQL готов"
    fi
}

# Функция проверки наличия и создания пустой базы данных в случае отсутствия.
create_db() {                             
    echo "Проверка наличия базы данных $SQL_DATABASE"
    if PGPASSWORD="$SQL_PASSWORD" psql -h "$SQL_HOST" -p "${SQL_PORT:-5432}" -U "$SQL_USER" -tAc "SELECT 1 FROM pg_database WHERE datname = '$SQL_DATABASE'" | grep -q 1; then
        echo "База данных $SQL_DATABASE уже существует"
    else
        # Чтобы в имени базы допустить спецсимволы,
        # используем двойные кавычки (экранируем \) в SQL-запросе "CREATE DATABASE \"$SQL_DATABASE\"
        PGPASSWORD="$SQL_PASSWORD" psql -h "$SQL_HOST" -p "${SQL_PORT:-5432}" -U "$SQL_USER" -c "CREATE DATABASE \"$SQL_DATABASE\""
        echo "База данных $SQL_DATABASE успешно создана"
    fi
}

# Обработка PostgreSQL
if [[ "$DATABASE" == "postgres" ]]; then  # Если база данных PostgreSQL,
    wait_for_postgres                       # Выполняется функция ожидания PostgreSQL.
    create_db                               # Выполняется функция проверки наличия и создания пустой базы данных в случае отсутствия.
fi

echo "Сбор статических файлов..."
python manage.py collectstatic --noinput --clear || {
    echo "Ошибка при сборе статических файлов"
    exit 1
}

# Выполнение миграций, управляется флагом RUN_MIGRATIONS
if [[ "${RUN_MIGRATIONS:-true}" == "true" ]]; then
    echo "Выполнение миграций БД RUN_MIGRATIONS=true"
    python manage.py migrate
else
    echo "Миграции пропускаются RUN_MIGRATIONS=false"
fi

# Запуск команды, заданной в DOCKER-COMPOSE
#python manage.py runserver 0.0.0.0:8000
exec "$@"