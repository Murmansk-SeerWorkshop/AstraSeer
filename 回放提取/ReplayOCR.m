#import <Foundation/Foundation.h>
#import <Vision/Vision.h>

// 输入图片路径，逐帧输出 JSON。坐标均以原图左上角为原点，归一化到 0–1。
int main(int argc, const char *argv[]) {
    @autoreleasepool {
        if (argc < 2) {
            fprintf(stderr, "用法：ReplayOCR frame1.jpg [frame2.jpg ...]\n");
            return 1;
        }
        VNRecognizeTextRequest *request = [VNRecognizeTextRequest new];
        request.recognitionLevel = VNRequestTextRecognitionLevelAccurate;
        request.recognitionLanguages = @[@"zh-Hans", @"en-US"];
        request.usesLanguageCorrection = NO;
        request.minimumTextHeight = 0.005;
#pragma clang diagnostic push
#pragma clang diagnostic ignored "-Wdeprecated-declarations"
        request.usesCPUOnly = YES;
#pragma clang diagnostic pop
        for (int i=1; i<argc; i++) @autoreleasepool {
            NSString *path = @(argv[i]);
            NSError *error = nil;
            NSData *input = [NSData dataWithContentsOfFile:path options:NSDataReadingMappedIfSafe error:&error];
            if (!input) {
                fprintf(stderr,"读取失败（%s）%s\n", argv[i],error.description.UTF8String);
                return 1;
            }
            VNImageRequestHandler *handler = [[VNImageRequestHandler alloc] initWithData:input options:@{}];
            if (!handler) {
                fprintf(stderr, "Vision 无法加载图片（%s）\n", argv[i]);
                return 1;
            }
            if (![handler performRequests:@[request] error:&error]) {
                fprintf(stderr, "OCR 失败（%s）%s\n", argv[i], error.description.UTF8String);
                return 1;
            }
            NSMutableArray *lines = [NSMutableArray array];
            for (VNRecognizedTextObservation *obs in request.results) {
                VNRecognizedText *result = [obs topCandidates:1].firstObject;
                if (!result) continue;
                CGRect box = obs.boundingBox;
                [lines addObject:@{@"text":result.string, @"confidence":@(result.confidence),
                    @"x":@(box.origin.x), @"y":@(1-box.origin.y-box.size.height),
                    @"w":@(box.size.width), @"h":@(box.size.height)}];
            }
            [lines sortUsingDescriptors:@[[NSSortDescriptor sortDescriptorWithKey:@"y" ascending:YES],
                                          [NSSortDescriptor sortDescriptorWithKey:@"x" ascending:YES]]];
            NSData *data = [NSJSONSerialization dataWithJSONObject:@{@"file":path,@"lines":lines}
                                         options:NSJSONWritingWithoutEscapingSlashes error:&error];
            if (!data) {
                fprintf(stderr, "JSON 编码失败：%s\n", error.description.UTF8String);
                return 1;
            }
            if (fwrite(data.bytes, 1, data.length, stdout) != data.length || putchar('\n') == EOF || fflush(stdout)) {
                perror("输出失败");
                return 1;
            }
        }
    }
    return 0;
}
