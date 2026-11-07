up:        ; docker compose up -d --build
down:      ; docker compose down
logs:      ; docker compose logs -f --tail=100
test:      ; cd backend && python manage.py test catalog -v 1
test-ui:   ; cd frontend && npm test
template:  ; python tools/build_template.py backend/assets/metadata_mau_chuan.xlsx
backup:    ; docker compose exec -T db pg_dump -U $${DB_USER:-marine} $${DB_NAME:-marine} | gzip > backup_$$(date +%F).sql.gz
