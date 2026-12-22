// Person mask of every frame of a video, with Apple's Vision. Usage: person in.mp4 WIDTH HEIGHT > gray8 frames
import AVFoundation
import CoreImage
import Vision

func fail(_ message: String) -> Never {
  FileHandle.standardError.write((message + "\n").data(using: .utf8)!)
  exit(1)
}

guard CommandLine.arguments.count == 4, let width = Int(CommandLine.arguments[2]),
  let height = Int(CommandLine.arguments[3])
else { fail("usage: person in.mp4 WIDTH HEIGHT > masks") }

let asset = AVURLAsset(url: URL(fileURLWithPath: CommandLine.arguments[1]))
let ready = DispatchSemaphore(value: 0)
var track: AVAssetTrack?
Task {
  track = try? await asset.loadTracks(withMediaType: .video).first
  ready.signal()
}
ready.wait()
guard let track, let reader = try? AVAssetReader(asset: asset) else { fail("cannot read the video") }
let output = AVAssetReaderTrackOutput(
  track: track,
  outputSettings: [kCVPixelBufferPixelFormatTypeKey as String: kCVPixelFormatType_32BGRA])
reader.add(output)
guard reader.startReading() else { fail("cannot decode the video") }

let request = VNGeneratePersonSegmentationRequest()
request.qualityLevel = .accurate
request.outputPixelFormat = kCVPixelFormatType_OneComponent8
let sequence = VNSequenceRequestHandler()  // remembers the previous frames: the mask flickers less
let context = CIContext(options: [.workingColorSpace: NSNull(), .outputColorSpace: NSNull()])
var mask = [UInt8](repeating: 0, count: width * height)

while let sample = output.copyNextSampleBuffer() {
  autoreleasepool {
    guard let picture = CMSampleBufferGetImageBuffer(sample) else { return }
    do { try sequence.perform([request], on: picture) } catch { fail("\(error)") }
    guard let found = request.results?.first?.pixelBuffer else { fail("no mask") }
    let small = CIImage(cvPixelBuffer: found)
    let scale = CGAffineTransform(
      scaleX: CGFloat(width) / small.extent.width, y: CGFloat(height) / small.extent.height)
    context.render(
      small.transformed(by: scale, highQualityDownsample: true), toBitmap: &mask, rowBytes: width,
      bounds: CGRect(x: 0, y: 0, width: width, height: height), format: .R8, colorSpace: nil)
    mask.withUnsafeBytes { FileHandle.standardOutput.write(Data($0)) }
  }
}
