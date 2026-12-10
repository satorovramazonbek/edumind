# Changelog

Format: [Keep a Changelog](https://keepachangelog.com/), versiyalash: [SemVer](https://semver.org/).

## [Unreleased]
### Added
- `Question` va `Choice` modellari, `0001_initial` migratsiyasi.
  - egasi — `settings.AUTH_USER_MODEL`; kontekst (kurs) va mavzu — `GenericForeignKey`,
    mavzu modeli `QUIZKIT["TOPIC_MODEL"]` orqali tekshiriladi (`get_topic_model()`).
  - savol turlari: `single`, `multiple`, `true_false`, `short`; qiyinlik: `easy`, `medium`, `hard`
    (`edumind-io` qiymatlari bilan bir xil).
  - qisqa javobli savolda qabul qilinadigan javoblar — `is_correct=True` variantlar;
    `matches_text_answer()` katta-kichik harf, bo'shliq va apostrof farqini e'tiborsiz qoldiradi.
  - `choice_errors()` — variantlar savol turiga mosligini tekshiradi (formset uchun).
  - `QuestionQuerySet`: `for_context`, `for_topic`, `for_topics`, `search`, `with_choices`.
- Mavzu o'chirilganda savollar o'chmaydi, mavzusiz qoladi (`post_delete` signali).
- Admin: savollar va ichki variantlar.

## [0.1.0] - 2026-12-10
### Added
- Paket skeleti: `pyproject.toml`, README, `AppConfig`.
- `quizkit.conf.quizkit_settings` — `QUIZKIT = {...}` sozlamalari va standart qiymatlar.
