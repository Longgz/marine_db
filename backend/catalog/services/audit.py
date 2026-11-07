from catalog.models import NhatKy


def log(user, doi_tuong, doi_tuong_id, hanh_dong, **chi_tiet):
    NhatKy.objects.create(user=user if getattr(user, "is_authenticated", False) else None,
                          doi_tuong=doi_tuong, doi_tuong_id=str(doi_tuong_id), hanh_dong=hanh_dong, chi_tiet=chi_tiet)
