import Foundation

/// 자막이 다룰 수 있는 언어 하나. 감지에 쓸 유니코드 범위를 함께 들고 있다.
public struct CaptionLanguage: Sendable, Equatable, Identifiable {
    /// 이 언어만 쓰는 문자 범위(예: 한글 음절). 한 글자만 나와도 이 언어로 확정한다.
    public let uniqueRanges: [ClosedRange<UInt32>]
    /// 여러 언어가 공유하는 문자 범위(예: 라틴 문자).
    public let sharedRanges: [ClosedRange<UInt32>]
    public let locale: Locale
    public let displayName: String

    public var id: String { locale.identifier }

    public init(locale: Locale, displayName: String,
                uniqueRanges: [ClosedRange<UInt32>], sharedRanges: [ClosedRange<UInt32>]) {
        self.locale = locale
        self.displayName = displayName
        self.uniqueRanges = uniqueRanges
        self.sharedRanges = sharedRanges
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

    private static func latinLanguage(_ id: String, _ name: String) -> CaptionLanguage {
        CaptionLanguage(locale: Locale(identifier: id), displayName: name, uniqueRanges: [], sharedRanges: latin)
    }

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

    /// 언어쌍으로 고를 수 있는 전부. 기준: 이 맥(macOS 26)에서 `SpeechTranscriber`
    /// 인식과 `Translation` 번역을 **둘 다** 지원하는 언어(2026-12-19 실측, 각각 45·47개의 교집합).
    public static let catalog: [CaptionLanguage] = [
        .korean, .english, .japanese, .chinese, .spanish, .french, .german, .italian, .portuguese, .hindi,
    ]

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
