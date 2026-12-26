# ooops-practice-09 — Flask + Redis в Kubernetes

Практическая работа №9: перенос приложения Flask+Redis в однонодовый кластер
minikube, пять реплик Flask, внутренний Service Redis, публикация приложения через
LoadBalancer и обновление образа с `v1` до `v2` через Rolling Update.

## Содержимое репозитория

| Путь | Описание |
| --- | --- |
| [`flask-redis/`](flask-redis/) | Исходники и Dockerfile приложения |
| [`k8s/flask.yml`](k8s/flask.yml) | Deployment Flask, пять реплик |
| [`k8s/flask-service.yml`](k8s/flask-service.yml) | LoadBalancer, внешний порт 8000 |
| [`k8s/redis.yml`](k8s/redis.yml) | Deployment Redis |
| [`k8s/redis-service.yml`](k8s/redis-service.yml) | ClusterIP для обращения по DNS-имени `redis` |
| [`screenshots/`](screenshots/) | Скриншоты выполнения работы |

## Подготовка кластера

Перед запуском остановите Compose-стеки предыдущей работы, чтобы освободить порты:

```bash
docker compose -f ../ooops-practice-08/flask-redis/compose.yaml down
docker compose -f ../ooops-practice-08/monitoring/compose.yaml down
```

В манифесте указан внешний адрес ВМ `192.168.122.95`. При другом адресе замените его:

```bash
sed -i 's/192\.168\.122\.95/НОВЫЙ_IP/g' k8s/flask-service.yml
```

Для стенда используются 2 CPU и 3072 МиБ RAM: ВМ имеет 4 ГиБ RAM, но minikube
не позволяет выделить кластеру все 4096 МиБ. Также требуется около 10 ГиБ свободного места.
Установка kubectl и minikube на Ubuntu 24.04:

```bash
curl -LO "https://dl.k8s.io/release/$(curl -L -s https://dl.k8s.io/release/stable.txt)/bin/linux/amd64/kubectl"
sudo install -o root -g root -m 0755 kubectl /usr/local/bin/kubectl
rm kubectl

curl -LO https://storage.googleapis.com/minikube/releases/latest/minikube_latest_amd64.deb
sudo dpkg -i minikube_latest_amd64.deb
rm minikube_latest_amd64.deb

sudo usermod -aG docker "$USER"
sudo swapoff -a
```

Перелогиньтесь после `usermod`, затем запустите кластер:

```bash
minikube start --driver=docker --cpus=2 --memory=3072mb
minikube status
kubectl get nodes -o wide
```

> **Скриншот `01-minikube-ready.png`:** запуск кластера и `minikube status`
> с работающими компонентами. На снимке узел ещё проходит начальную инициализацию;
> его дальнейшую готовность подтверждают запущенные поды в шаге 3.

![Запуск minikube](screenshots/01-minikube-ready.png)

## 1. Сборка и загрузка образов

Из корня проекта:

```bash
docker build -t flask:v1 --build-arg APP_VERSION=v1 flask-redis/
minikube image load flask:v1
docker pull redis:7-alpine
minikube image load redis:7-alpine
minikube image ls
```

Образ `flask:v1` собирается локальным Docker и загружается внутрь minikube.
`imagePullPolicy: IfNotPresent` позволяет Deployment использовать загруженный образ.

> **Скриншот `02-minikube-images.png`:** успешная сборка и наличие
> `flask:v1` и `redis:7-alpine` в `minikube image ls`.

![Образы в minikube](screenshots/02-minikube-images.png)

## 2. Развёртывание приложения

```bash
kubectl apply -f k8s/
kubectl get deployments
kubectl get pods -o wide --show-labels
kubectl get services
```

Дождитесь `READY 1/1` у пяти подов Flask и одного пода Redis. Service `redis`
имеет тип `ClusterIP` и доступен только внутри кластера. Service `service-devops`
направляет внешний порт `8000` на порт `5000` подов Flask.

> **Скриншот `03-pods-running.png`:** пять Flask-подов и Redis в `Running`,
> видны имена реплик и метки.

![Поды приложения](screenshots/03-pods-running.png)

> **Скриншот `04-services.png`:** `service-devops` с типом LoadBalancer,
> портом 8000 и external IP, а также `redis` с типом ClusterIP.

![Сервисы Kubernetes](screenshots/04-services.png)

Если поды не запускаются:

```bash
kubectl describe pod ИМЯ_ПОДА
kubectl logs ИМЯ_ПОДА
```

В Deployment явно задано `REDIS_PORT=6379`: Kubernetes автоматически создаёт
одноимённую переменную со значением `tcp://IP:6379` для Service `redis`, а приложению
нужен числовой порт.

## 3. Публикация и балансировка

В отдельном терминале ВМ запустите туннель и оставьте его работать:

```bash
minikube tunnel --bind-address 192.168.122.95
```

В другом терминале сделайте несколько запросов:

```bash
for i in {1..10}; do curl http://192.168.122.95:8000; done
```

В ответах должны встречаться разные имена подов — Service балансирует запросы
между пятью репликами. Счётчик общий, потому что реплики обращаются к одному Redis.

> **Скриншот `05-load-balancing.png`:** серия ответов `v1` с разными
> именами Flask-подов и возрастающим счётчиком.

![Балансировка между репликами](screenshots/05-load-balancing.png)

Для проверки с хоста откройте `http://192.168.122.95:8000` и несколько раз
обновите страницу. Дополнительный проброс портов для libvirt NAT не требуется.

> **Скриншот `06-browser-v1.png`:** страница приложения версии v1 в браузере,
> виден адрес и имя обслужившего запрос пода.

![Приложение v1 в браузере](screenshots/06-browser-v1.png)

## 4. Rolling Update до v2

Соберите новый образ с другим тегом и другой строкой версии:

```bash
docker build -t flask:v2 --build-arg APP_VERSION=v2 flask-redis/
minikube image load flask:v2
minikube image ls | grep flask
```

> **Скриншот `07-image-v2.png`:** успешная сборка и наличие обоих образов
> `flask:v1` и `flask:v2`.

![Образ версии v2](screenshots/07-image-v2.png)

Обновите контейнер в Deployment и проследите за rollout:

```bash
kubectl set image deployment/flask-app flask=flask:v2
kubectl rollout status deployment/flask-app
kubectl get pods -w
```

После появления новых подов старые будут постепенно удалены. Нажмите Ctrl+C после
завершения обновления и проверьте историю и ответ приложения:

```bash
kubectl rollout history deployment/flask-app
kubectl describe deployment flask-app
for i in {1..5}; do curl http://192.168.122.95:8000; done
```

> **Скриншот `08-rolling-update.png`:** образ `flask:v2`, пять доступных
> реплик и события Rolling Update в описании Deployment.

![Rolling Update](screenshots/08-rolling-update.png)

> **Скриншот `09-app-v2.png`:** браузер с ответом `Hello from Kubernetes v2!`,
> именем нового пода и сохранённым общим счётчиком Redis.

![Приложение после обновления](screenshots/09-app-v2.png)

При необходимости откат проверяется командой `kubectl rollout undo deployment/flask-app`,
но перед итоговым скриншотом v2 откат выполнять не нужно.

## Результат

* minikube запущен, kubectl подключён к кластеру;
* Flask работает в пяти репликах, Redis — в одной;
* LoadBalancer распределяет запросы между репликами, Redis доступен по ClusterIP;
* выполнен Rolling Update с `flask:v1` на `flask:v2` без остановки всего приложения.

Удаление ресурсов практики:

```bash
kubectl delete -f k8s/
```
