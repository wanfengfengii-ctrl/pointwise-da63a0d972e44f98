SUPPORTED_LANGUAGES = frozenset({'zh-Hans', 'en'})


class ProofValidationError(ValueError):
    pass


def validate_proof(content, language):
    if not isinstance(content, str) or not content.strip():
        raise ProofValidationError('invalid_content')
    try:
        content.encode('utf-8')
    except UnicodeEncodeError as exc:
        raise ProofValidationError('invalid_content') from exc
    if not isinstance(language, str) or language not in SUPPORTED_LANGUAGES:
        raise ProofValidationError('unsupported_language')
