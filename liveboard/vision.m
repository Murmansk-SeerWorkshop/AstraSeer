// Read one OCR montage (PNG) from stdin. The captured frame is never saved.
#import <Foundation/Foundation.h>
#import <Vision/Vision.h>

int main(void) {
    @autoreleasepool {
        NSData *data = [[NSFileHandle fileHandleWithStandardInput] readDataToEndOfFile];
        if (!data.length || data.length > 4194304) return 2;
        VNRecognizeTextRequest *request = [VNRecognizeTextRequest new];
        request.recognitionLevel = VNRequestTextRecognitionLevelAccurate;
        request.recognitionLanguages = @[@"zh-Hans", @"en-US"];
        request.usesLanguageCorrection = NO;
        request.minimumTextHeight = 0.009;
        #pragma clang diagnostic push
        #pragma clang diagnostic ignored "-Wdeprecated-declarations"
        request.usesCPUOnly = YES;
        #pragma clang diagnostic pop
        VNImageRequestHandler *handler = [[VNImageRequestHandler alloc] initWithData:data options:@{}];
        NSError *error = nil;
        if (!handler || ![handler performRequests:@[request] error:&error]) {
            fprintf(stderr, "Vision OCR unavailable.\n");
            return 3;
        }
        NSMutableArray *lines = [NSMutableArray array];
        for (VNRecognizedTextObservation *obs in request.results) {
            VNRecognizedText *result = [obs topCandidates:1].firstObject;
            if (!result) continue;
            CGRect b = obs.boundingBox;
            [lines addObject:@{@"text":result.string, @"x":@(b.origin.x), @"w":@(b.size.width),
                              @"y":@(1-b.origin.y-b.size.height), @"h":@(b.size.height)}];
        }
        NSData *json = [NSJSONSerialization dataWithJSONObject:lines options:0 error:&error];
        if (!json) return 4;
        [[NSFileHandle fileHandleWithStandardOutput] writeData:json];
    }
    return 0;
}
