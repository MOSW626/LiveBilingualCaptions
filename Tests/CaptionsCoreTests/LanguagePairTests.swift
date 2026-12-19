import Testing
import Foundation
@testable import CaptionsCore

// 언어쌍 선택·사용자 용어집 (2026-12-19).

@Test func 언어쌍_ID로_테이블을_만든다() {
    let table = LanguageTable.pair(["ja-JP", "en-US"])
    #expect(table.languages == [.japanese, .english])
    #expect(table.target(for: .japanese) == .english)
    #expect(table.target(for: .english) == .japanese)
}

@Test func 잘못된_언어쌍은_한영으로_돌아간다() {
    #expect(LanguageTable.pair(["xx-XX", "en-US"]).languages == LanguageTable.default.languages)
    #expect(LanguageTable.pair(["ko-KR", "ko-KR"]).languages == LanguageTable.default.languages)
    #expect(LanguageTable.pair(["ko-KR"]).languages == LanguageTable.default.languages)
}

@Test func 카탈로그_ID는_서로_다르다() {
    let ids = CaptionLanguage.catalog.map(\.id)
    #expect(Set(ids).count == ids.count)
}

@Test func 가나가_있으면_일본어_한자만이면_쌍의_첫_언어() {
    let table = LanguageTable.pair(["zh-CN", "ja-JP"])
    #expect(table.detect("今日はいい天気", current: .chinese) == .japanese)
    #expect(table.detect("今天天气很好", current: .japanese) == .chinese)
}

@Test func 옛_설정엔_언어쌍이_없어도_한영으로_읽힌다() throws {
    var old = Settings.default
    old.languagePair = ["ja-JP", "en-US"]
    var json = try JSONSerialization.jsonObject(with: JSONEncoder().encode(old)) as! [String: Any]
    json.removeValue(forKey: "languagePair")
    json.removeValue(forKey: "customTerms")
    let decoded = try JSONDecoder().decode(Settings.self, from: JSONSerialization.data(withJSONObject: json))
    #expect(decoded.languagePair == Settings.defaultLanguagePair)
    #expect(decoded.customTerms.isEmpty)
}

@Test func 언어쌍과_용어집은_저장된다() throws {
    var settings = Settings.default
    settings.languagePair = ["es-ES", "ko-KR"]
    settings.customTerms = ["안연수", "Roboticus"]
    let decoded = try JSONDecoder().decode(Settings.self, from: JSONEncoder().encode(settings))
    #expect(decoded == settings)
}

@MainActor
private final class Recorder: ReconfigureRequesting {
    var count = 0
    func requestReconfigure(configuration: PipelineConfiguration) { count += 1 }
}

@Test @MainActor func 언어쌍이_바뀌면_재구성하고_번역쌍도_다시_조회한다() {
    let recorder = Recorder()
    var new = Settings.default
    new.languagePair = ["ja-JP", "ko-KR"]
    let result = applySettingsChange(old: .default, new: new, running: true,
                                     configuration: PipelineConfiguration(source: .microphone, language: .korean, sensitivity: .medium),
                                     controller: recorder)
    #expect(result.captureChanged && result.pairChanged && result.didReconfigure)
    #expect(recorder.count == 1)
}

@Test @MainActor func 용어집이_바뀌면_재구성한다() {
    let recorder = Recorder()
    var new = Settings.default
    new.customTerms = ["Anthropic"]
    let result = applySettingsChange(old: .default, new: new, running: true,
                                     configuration: PipelineConfiguration(source: .microphone, language: .korean, sensitivity: .medium),
                                     controller: recorder)
    #expect(result.captureChanged && !result.pairChanged)
    #expect(recorder.count == 1)
}

@Test func 용어집은_학습된_용어보다_앞에_중복_없이_붙는다() {
    var extractor = ContextHintExtractor()
    extractor.pinned = ["Claude", "안연수"]
    extractor.ingestFinal("I met Claude and Anthropic.", language: .english)
    #expect(extractor.terms(for: .english) == ["Claude", "안연수", "Anthropic"])
    #expect(extractor.terms(for: .korean) == ["Claude", "안연수"])
}

@Test func 언어는_20개가_넘는다() {
    #expect(CaptionLanguage.catalog.count >= 20)
}

@Test func 받아쓰기_언어가_낀_쌍은_자동_모드가_없다() {
    #expect(LanguageTable.pair(["ko-KR", "en-US"]).supportsAutoMode)
    #expect(LanguageTable.pair(["ja-JP", "zh-TW"]).supportsAutoMode)
    #expect(!LanguageTable.pair(["ko-KR", "ru-RU"]).supportsAutoMode)
    #expect(!LanguageTable.pair(["vi-VN", "th-TH"]).supportsAutoMode)
}
