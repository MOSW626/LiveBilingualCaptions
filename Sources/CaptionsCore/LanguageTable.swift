import Foundation

/// 자막이 다룰 수 있는 언어 하나. 감지에 쓸 유니코드 범위를 함께 들고 있다.
public struct CaptionLanguage: Sendable, Equatable, Identifiable {
    /// 이 언어만 쓰는 문자 범위(예: 한글 음절). 한 글자만 나와도 이 언어로 확정한다.
    public let uniqueRanges: [ClosedRange<UInt32>]
    /// 여러 언어가 공유하는 문자 범위(예: 라틴 문자).
    public let sharedRanges: [ClosedRange<UInt32>]
    public let locale: Locale
    public let displayName: String
    /// true면 `SpeechTranscriber`가 이 언어를 몰라 `DictationTranscriber`로 듣는다. 받아쓰기는
    /// 자동 모드 중재가 깨지므로(CLAUDE.md) 이 언어가 낀 쌍은 고정 모드로만 쓴다.
    public let usesDictation: Bool

    public var id: String { locale.identifier }

    public init(locale: Locale, displayName: String,
                uniqueRanges: [ClosedRange<UInt32>], sharedRanges: [ClosedRange<UInt32>],
                usesDictation: Bool = false) {
        self.locale = locale
        self.displayName = displayName
        self.uniqueRanges = uniqueRanges
        self.sharedRanges = sharedRanges
        self.usesDictation = usesDictation
    }

    public static let korean = CaptionLanguage(
        locale: Locale(identifier: "ko-KR"), displayName: "한국어",
        uniqueRanges: [0xAC00...0xD7A3, 0x1100...0x11FF, 0x3130...0x318F],
        sharedRanges: [])

    public static let english = CaptionLanguage(
        locale: Locale(identifier: "en-US"), displayName: "영어",
        uniqueRanges: [],
        sharedRanges: [0x41...0x5A, 0x61...0x7A])

    /// 로마자(악센트 포함). 서유럽 언어끼리는 글자만으로 못 가른다 — 자동 모드의 실제 판정은
    /// 인식기 두 벌의 신뢰도(`SpeechPipeline`)가 하므로 여기 범위는 보조 근거일 뿐이다.
    private static let latin: [ClosedRange<UInt32>] = [0x41...0x5A, 0x61...0x7A, 0xC0...0x24F]
    private static let han: [ClosedRange<UInt32>] = [0x4E00...0x9FFF, 0x3400...0x4DBF]

    private static func latinLanguage(_ id: String, _ name: String, dictation: Bool = false) -> CaptionLanguage {
        CaptionLanguage(locale: Locale(identifier: id), displayName: name, uniqueRanges: [], sharedRanges: latin,
                        usesDictation: dictation)
    }

    private static func scriptLanguage(_ id: String, _ name: String, _ unique: [ClosedRange<UInt32>] = [],
                                       shared: [ClosedRange<UInt32>] = []) -> CaptionLanguage {
        CaptionLanguage(locale: Locale(identifier: id), displayName: name, uniqueRanges: unique, sharedRanges: shared,
                        usesDictation: true)
    }
    private static let cyrillic: [ClosedRange<UInt32>] = [0x0400...0x04FF]

    public static let japanese = CaptionLanguage(
        locale: Locale(identifier: "ja-JP"), displayName: "일본어",
        uniqueRanges: [0x3040...0x309F, 0x30A0...0x30FF], sharedRanges: han)
    public static let chinese = CaptionLanguage(
        locale: Locale(identifier: "zh-CN"), displayName: "중국어",
        uniqueRanges: [], sharedRanges: han)
    public static let hindi = CaptionLanguage(
        locale: Locale(identifier: "hi-IN"), displayName: "힌디어",
        uniqueRanges: [0x0900...0x097F], sharedRanges: [])
    public static let spanish = latinLanguage("es-ES", "스페인어")
    public static let french = latinLanguage("fr-FR", "프랑스어")
    public static let german = latinLanguage("de-DE", "독일어")
    public static let italian = latinLanguage("it-IT", "이탈리아어")
    public static let portuguese = latinLanguage("pt-BR", "포르투갈어")
    public static let chineseTraditional = CaptionLanguage(
        locale: Locale(identifier: "zh-TW"), displayName: "중국어(번체)",
        uniqueRanges: [], sharedRanges: han)

    // 아래는 받아쓰기 전용(`usesDictation`). 대표 지역 하나씩.
    public static let dictationOnly: [CaptionLanguage] = [
        scriptLanguage("ru-RU", "러시아어", shared: cyrillic),
        scriptLanguage("uk-UA", "우크라이나어", shared: cyrillic),
        scriptLanguage("ar-SA", "아랍어", [0x0600...0x06FF]),
        scriptLanguage("he-IL", "히브리어", [0x0590...0x05FF]),
        scriptLanguage("th-TH", "태국어", [0x0E00...0x0E7F]),
        latinLanguage("vi-VN", "베트남어", dictation: true),
        latinLanguage("id-ID", "인도네시아어", dictation: true),
        latinLanguage("ms-MY", "말레이어", dictation: true),
        latinLanguage("tr-TR", "튀르키예어", dictation: true),
        latinLanguage("nl-NL", "네덜란드어", dictation: true),
        latinLanguage("pl-PL", "폴란드어", dictation: true),
        latinLanguage("sv-SE", "스웨덴어", dictation: true),
        latinLanguage("da-DK", "덴마크어", dictation: true),
        latinLanguage("nb-NO", "노르웨이어", dictation: true),
        latinLanguage("fi-FI", "핀란드어", dictation: true),
    ]

    /// 언어쌍으로 고를 수 있는 전부(26개). 기준: 이 맥(macOS 26)에서 `Translation`(47)이 번역하고
    /// `SpeechTranscriber`(45) 또는 `DictationTranscriber`(54)가 인식하는 언어(2026-12-19 실측).
    /// 앞의 11개는 `SpeechTranscriber`, 나머지는 받아쓰기다.
    public static let catalog: [CaptionLanguage] = [
        .korean, .english, .japanese, .chinese, .chineseTraditional, .spanish, .french, .german, .italian,
        .portuguese, .hindi,
    ] + dictationOnly

    /// 한 글자가 대략 정사각형(전각)인 문자 체계. 자막 줄 길이 상한을 잴 때 쓴다.
    public var isFullWidthScript: Bool {
        ["ko", "ja", "zh"].contains(locale.language.languageCode?.identifier)
    }

    func uniqueHits(in scalars: String.UnicodeScalarView) -> Int {
        scalars.count { s in uniqueRanges.contains { $0.contains(s.value) } }
    }

    func sharedHits(in scalars: String.UnicodeScalarView) -> Int {
        scalars.count { s in sharedRanges.contains { $0.contains(s.value) } }
    }
}

/// 앱이 아는 언어들의 목록. 감지·전환·번역 대상 선택이 전부 이 테이블만 읽는다.
public struct LanguageTable: Sendable {
    public let languages: [CaptionLanguage]

    public init(languages: [CaptionLanguage]) { self.languages = languages }

    public static let `default` = LanguageTable(languages: [.korean, .english])

    /// 설정에 저장된 언어쌍 ID 두 개로 테이블을 만든다. 모르는 ID·같은 언어 두 번·개수
    /// 불일치면 기본(한·영)으로 돌아간다 — 설정 하나 때문에 앱이 못 뜨게 하지 않는다.
    /// 두 언어를 동시에 듣는 자동 모드를 쓸 수 있는가. 받아쓰기 언어가 끼면 안 된다.
    public var supportsAutoMode: Bool { !languages.contains(where: \.usesDictation) }

    public static func pair(_ ids: [String]) -> LanguageTable {
        let languages = ids.compactMap { id in CaptionLanguage.catalog.first { $0.id == id } }
        guard languages.count == 2, languages[0] != languages[1] else { return .default }
        return LanguageTable(languages: languages)
    }

    public func language(id: String) -> CaptionLanguage? {
        languages.first { $0.id == id }
    }

    /// 공유 범위(라틴 등)만으로 언어를 정할 때 요구하는 최소 글자 수.
    /// 이보다 적으면 근거가 약하다고 보고 판단을 보류한다.
    private static let sharedHitThreshold = 3

    /// 스펙 §6.4 의 감지 규칙.
    public func detect(_ text: String, current: CaptionLanguage) -> CaptionLanguage {
        let scalars = text.unicodeScalars

        // 1) 고유 범위가 잡히면 그 언어로 확정. 둘 이상이면 글자 수가 많은 쪽.
        let uniqueMatches = languages
            .map { ($0, $0.uniqueHits(in: scalars)) }
            .filter { $0.1 > 0 }
        if let best = uniqueMatches.max(by: { $0.1 < $1.1 }) {
            return best.0
        }

        // 2) 공유 범위만 있으면 테이블 순서상 첫 번째. 단 최소 글자 수를 넘겨야 한다.
        for language in languages where language.sharedHits(in: scalars) >= Self.sharedHitThreshold {
            return language
        }

        // 3) 근거가 없으면 현재 언어 유지.
        return current
    }

    /// 3개 이상일 때 설정한 대상을 우선한다. 자기 자신/없는 ID는 첫 다른 언어로 복구한다.
    public func target(for source: CaptionLanguage, preferredID: String? = nil) -> CaptionLanguage? {
        if languages.count >= 3, let preferredID,
           let preferred = language(id: preferredID), preferred != source {
            return preferred
        }
        return languages.first { $0 != source }
    }
}
