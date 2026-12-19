import Testing
import Foundation
@testable import CaptionsCore

// 실측(2026-12-19, ja·ko 자동 모드, 17초 연속 발화) 회귀:
// 1) 승자가 없을 때 두 언어 partial이 같은 발화 줄을 번갈아 덮어써, 진행 중 줄이 이미
//    끝난 문장들 위에서 바뀌었다.
// 2) 한국어 쪽 오인식 final(0.56)이 일본어 final(0.92)보다 1.5초 먼저 와서 0.4초 grace 뒤
//    채택됐고, 정답인 일본어 final은 "낡은 final"로 버려졌다.

private func chunk(_ text: String, _ language: CaptionLanguage, final: Bool = false,
                   _ start: Double, _ end: Double, confidence: Double? = nil) -> TranscriptionChunk {
    TranscriptionChunk(text: text, isFinal: final, start: start, end: end, runID: 1,
                       language: language, confidence: confidence)
}

private func makeArbitrator(clock: any DualArbitratorClock) -> (DualArbitrator, AsyncThrowingStream<TranscriptionChunk, any Error>) {
    let (stream, continuation) = AsyncThrowingStream<TranscriptionChunk, any Error>.makeStream()
    return (DualArbitrator(initialWinner: .japanese, clock: clock, continuation: continuation), stream)
}

private func drain(_ arbitrator: DualArbitrator, _ stream: AsyncThrowingStream<TranscriptionChunk, any Error>) async -> [String] {
    await arbitrator.sideEnded(.a, error: nil)
    await arbitrator.sideEnded(.b, error: nil)
    var out: [String] = []
    do { for try await c in stream { out.append(c.text) } } catch {}
    return out
}

@Test func 승자가_없을_때_partial은_한_언어만_보인다() async {
    let (arb, stream) = makeArbitrator(clock: NeverGraceClock())
    await arb.ingest(chunk("今日は", .japanese, 0, 1.1), side: .a)
    await arb.ingest(chunk("거", .korean, 0, 2.0), side: .b)      // 조금 앞섰을 뿐 — 주인 유지
    await arb.ingest(chunk("今日はロボット", .japanese, 0, 2.0), side: .a)
    #expect(await drain(arb, stream) == ["今日は", "今日はロボット"])
}

@Test func 주인이_멎고_상대가_한참_앞서가면_상대로_넘어간다() async {
    let (arb, stream) = makeArbitrator(clock: NeverGraceClock())
    await arb.ingest(chunk("거", .korean, 0, 1.0), side: .b)
    await arb.ingest(chunk("今日は", .japanese, 0, 1.1), side: .a)
    await arb.ingest(chunk("今日はロボット工学", .japanese, 0, 3.0), side: .a) // 2초 앞섰다
    #expect(await drain(arb, stream) == ["거", "今日はロボット工学"])
}

@Test func 상대가_같은_구간을_아직_전사_중이면_grace가_지나도_그_final을_기다린다() async {
    let clock = ManualGraceClock()
    let (arb, stream) = makeArbitrator(clock: clock)
    await arb.ingest(chunk("저거 그거", .korean, final: true, 0, 13.38, confidence: 0.564), side: .b)
    await arb.ingest(chunk("今日は…", .japanese, 0, 14.5), side: .a) // 같은 구간을 아직 전사 중
    await clock.fire()                                                  // 첫 grace 만료
    try? await Task.sleep(for: .milliseconds(50))
    // 실측: 상대 partial은 ~1초 간격 묶음으로 온다 — grace(0.4초) 사이에 새 partial이 없어도
    // 상대 발화가 아직 열려 있으면 기다려야 한다.
    await clock.fire()                                                  // 둘째 grace 만료
    try? await Task.sleep(for: .milliseconds(50))
    await arb.ingest(chunk("今日はロボット工学の基礎について話します。", .japanese, final: true, 0, 16.68, confidence: 0.924), side: .a)
    let out = await drain(arb, stream)
    #expect(out.last == "今日はロボット工学の基礎について話します。")
    #expect(!out.contains("저거 그거"))
}

@Test func 상대가_조용하면_grace_뒤_기다리던_final을_채택한다() async {
    let clock = ManualGraceClock()
    let (arb, stream) = makeArbitrator(clock: clock)
    await arb.ingest(chunk("첫 문장", .korean, final: true, 0, 1, confidence: 0.9), side: .b)
    await clock.fire()
    try? await Task.sleep(for: .milliseconds(50))
    await arb.ingest(chunk("다음", .korean, 2, 2.5), side: .b)
    #expect(await drain(arb, stream) == ["첫 문장", "다음"])
}

@Test func 시작_시각이_달라도_구간이_겹치면_짝으로_비교한다() async {
    let (arb, stream) = makeArbitrator(clock: NeverGraceClock())
    await arb.ingest(chunk("오인식", .korean, final: true, 0, 5, confidence: 0.5), side: .b)
    await arb.ingest(chunk("正解です。", .japanese, final: true, 3, 5.2, confidence: 0.9), side: .a) // 무음 제거로 3초 늦은 시작
    #expect(await drain(arb, stream) == ["正解です。"])
}
