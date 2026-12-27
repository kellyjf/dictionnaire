// Optional macOS 26 helper. Read one 16 kHz mono signed 16-bit take from stdin.
// Use only an already installed French model. No audio files or answer hints.
import AVFoundation
import Foundation
import Speech

func transcribe(_ data: Data) async throws -> String {
    let locale = Locale(identifier: "fr_FR")
    guard await DictationTranscriber.installedLocales.contains(where: { $0.identifier == locale.identifier }) else {
        exit(2)
    }
    let module = DictationTranscriber(locale: locale, preset: .phrase)
    let formats = await module.availableCompatibleAudioFormats
    guard let format = formats.first(where: {
        $0.sampleRate == 16000 && $0.channelCount == 1 && $0.commonFormat == .pcmFormatInt16
    }), let buffer = AVAudioPCMBuffer(pcmFormat: format, frameCapacity: AVAudioFrameCount(data.count / 2)),
        let samples = buffer.int16ChannelData?[0] else { exit(3) }
    buffer.frameLength = buffer.frameCapacity
    data.copyBytes(to: UnsafeMutableRawBufferPointer(start: samples, count: data.count))

    let analyzer = SpeechAnalyzer(modules: [module])
    let results = Task {
        var answer = ""
        for try await part in module.results {
            answer += String(part.text.characters)
        }
        return answer
    }
    let stream = AsyncStream<AnalyzerInput> { input in
        input.yield(AnalyzerInput(buffer: buffer))
        input.finish()
    }
    try await analyzer.start(inputSequence: stream)
    try await analyzer.finalizeAndFinishThroughEndOfInput()
    return try await results.value
}

let data = FileHandle.standardInput.readDataToEndOfFile()
guard !data.isEmpty && data.count <= 16 * 32000 && data.count.isMultiple(of: 2) else { exit(3) }
do {
    print(try await transcribe(data))
} catch {
    exit(4)
}
