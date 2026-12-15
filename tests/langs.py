"""Run a test class in one interface language (most older tests check the
Portuguese texts, which is also a check of pt_BR.po)."""
from chance import i18n


class InLanguage:
    LANGUAGE = "pt_BR"

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls._old_language = i18n.set_language(cls.LANGUAGE)

    @classmethod
    def tearDownClass(cls):
        i18n.set_language(cls._old_language)
        super().tearDownClass()
