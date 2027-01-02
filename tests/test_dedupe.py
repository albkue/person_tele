from src.processors.dedupe import dedupe_jobs, job_key, normalize


def job(title, company, **kw):
    return {"title": title, "company": company, **kw}


def test_same_company_and_title_across_sources_keeps_the_richest():
    thin = job("Data Analyst", "ACME Co., Ltd.")
    rich = job("data  analyst!", "acme", salary="$500", raw_text="SQL")
    assert dedupe_jobs([thin, rich], []) == [rich]


def test_already_sent_from_another_source_is_dropped():
    assert dedupe_jobs([job("Data Analyst", "ACME")], [job("Data Analyst", "Acme PLC")]) == []


def test_unknown_company_is_never_merged():
    rows = [job("Data Analyst", None), job("Data Analyst", None)]
    assert dedupe_jobs(rows, []) == rows


def test_khmer_vowel_signs_survive_normalising():
    assert normalize("អ្នកវិភាគ ទិន្នន័យ។") == "អ្នកវិភាគ ទិន្នន័យ"
    assert job_key(job("អ្នកវិភាគ", "ABC")) != job_key(job("អ្នកវេភាគ", "ABC"))
