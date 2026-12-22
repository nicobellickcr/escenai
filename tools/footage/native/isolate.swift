// Apple's Sound Isolation (high-quality voice model), offline. Usage: isolate in.wav out.wav
// The output is moved back by the model's own delay, so it lines up with the input sample for sample.
// The standard model (kAUSoundIsolationSoundType_Voice) removes everything above 11 kHz; this one keeps it.
import AVFoundation
import AudioToolbox

func fail(_ message: String) -> Never {
  FileHandle.standardError.write((message + "\n").data(using: .utf8)!)
  exit(1)
}

func isolate(_ source: String, _ target: String) throws {
  let file = try AVAudioFile(forReading: URL(fileURLWithPath: source))
  let engine = AVAudioEngine(), player = AVAudioPlayerNode()
  let unit = AVAudioUnitEffect(
    audioComponentDescription: AudioComponentDescription(
      componentType: kAudioUnitType_Effect, componentSubType: kAudioUnitSubType_AUSoundIsolation,
      componentManufacturer: kAudioUnitManufacturer_Apple, componentFlags: 0, componentFlagsMask: 0))
  engine.attach(player)
  engine.attach(unit)
  engine.connect(player, to: unit, format: file.processingFormat)
  engine.connect(unit, to: engine.mainMixerNode, format: file.processingFormat)
  try engine.enableManualRenderingMode(.offline, format: file.processingFormat, maximumFrameCount: 4096)
  for (parameter, value) in [
    (kAUSoundIsolationParam_WetDryMixPercent, Float(100)),
    (kAUSoundIsolationParam_SoundToIsolate, Float(kAUSoundIsolationSoundType_HighQualityVoice)),
  ] {
    let status = AudioUnitSetParameter(
      unit.audioUnit, AudioUnitParameterID(parameter), kAudioUnitScope_Global, 0, value, 0)
    if status != 0 { fail("this Mac refused the voice model (status \(status)); it needs macOS 15 or later") }
  }
  try engine.start()
  player.scheduleFile(file, at: nil)
  player.play()
  var skip = Int((unit.auAudioUnit.latency * file.processingFormat.sampleRate).rounded())
  let out = try AVAudioFile(forWriting: URL(fileURLWithPath: target), settings: file.fileFormat.settings)
  let buffer = AVAudioPCMBuffer(pcmFormat: engine.manualRenderingFormat, frameCapacity: 4096)!
  while out.length < file.length {
    guard try engine.renderOffline(4096, to: buffer) == .success else { fail("rendering stopped early") }
    var frames = Int(buffer.frameLength)
    let drop = min(skip, frames)
    skip -= drop
    frames = min(frames - drop, Int(file.length - out.length))
    if frames <= 0 { continue }
    for channel in 0..<Int(buffer.format.channelCount) where drop > 0 {
      let data = buffer.floatChannelData![channel]
      memmove(data, data + drop, frames * MemoryLayout<Float>.size)
    }
    buffer.frameLength = AVAudioFrameCount(frames)
    try out.write(from: buffer)
    buffer.frameLength = buffer.frameCapacity
  }
}

guard CommandLine.arguments.count == 3 else { fail("usage: isolate in.wav out.wav") }
do { try isolate(CommandLine.arguments[1], CommandLine.arguments[2]) } catch { fail("\(error)") }
