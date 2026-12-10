# Changelog

Format: [Keep a Changelog](https://keepachangelog.com/), versiyalash: [SemVer](https://semver.org/).

## [0.2.0] - 2026-12-10
### Added
- Test modellari (`0002` migratsiyasi): `Quiz`, `QuizQuestion`, `QuizRule`, `Attempt`, `Answer`.
  Kontekst va mavzu `Question` dagidek `GenericForeignKey` (`context_ct`, `topic_ct`).
- Baholash strategiyalari (Strategy + Factory): `AllOrNothing`, `PartialCredit`, `NegativeMarking`;
  `register_scoring` bilan yangi usul qo'shish. Qisqa javob `normalize_answer` bilan solishtiriladi.
- `selectors`: qo'lda va qoida bo'yicha tasodifiy tanlash, savol/variantlarni aralashtirish,
  e'lon qilishdan oldingi tekshiruv.
- `services`: `set_manual_questions`, `publish_quiz`, `preview_questions`, `create_attempt`,
  `grade_attempt`.
- Signallar (Observer): `quiz_published`, `attempt_graded`. Mavzu o'chirilganda unga tegishli
  tanlash qoidalari ham o'chiriladi.
- Admin: testlar va urinishlar; mustaqil view'lar (`quiz_list`, `quiz_detail`).
- `example_project/` — paketni EduMind'siz ko'rsatuvchi "haydovchilik testi" loyihasi.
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
