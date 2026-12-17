// Decodes every stream of every .avi under a folder the way port/kz1hd/sail.cpp does: FFmpeg loaded at run time
// through port/kz1hd/ffmpeg_dyn.h (on Windows, the DLLs beside the exe), video scaled to RGBA with swscale, audio
// resampled to 48 kHz stereo float with swresample. Needs the game's files: built and run by tools/movie-check.sh,
// not a host test. Prints one line per movie and fails on a movie that does not open, a stream with no decoder, a
// decode or resample error, or a stream with no frames.
// Usage: movie_check FOLDER (the game's PS3_GAME/USRDIR: 28 movies in Movies, 2 in Menu)
extern "C" {
#include <libavcodec/avcodec.h>
#include <libavformat/avformat.h>
#include <libswresample/swresample.h>
#include <libswscale/swscale.h>
}
#define KZ_FF_IMPL
#include "../port/kz1hd/ffmpeg_dyn.h"
#include <algorithm>
#include <filesystem>
#include <vector>

static bool check(const std::string& path)
{
    AVFormatContext* fmt = nullptr;
    if (avformat_open_input(&fmt, path.c_str(), nullptr, nullptr) < 0 || avformat_find_stream_info(fmt, nullptr) < 0) {
        printf("%s: does not open\n", path.c_str());
        avformat_close_input(&fmt);
        return false;
    }
    const unsigned n = fmt->nb_streams;
    std::vector<AVCodecContext*> dec(n);
    std::vector<SwrContext*> swr(n);
    std::vector<long> frames(n);
    SwsContext* sws = nullptr;
    long errors = 0;
    for (unsigned i = 0; i < n; i++) {
        const AVCodec* c = avcodec_find_decoder(fmt->streams[i]->codecpar->codec_id);
        AVCodecContext* d = c ? avcodec_alloc_context3(c) : nullptr;
        if (!d || avcodec_parameters_to_context(d, fmt->streams[i]->codecpar) < 0 || avcodec_open2(d, c, nullptr) < 0) {
            printf("%s: no decoder for stream %u\n", path.c_str(), i);
            avcodec_free_context(&d);
            errors++;
            continue;
        }
        dec[i] = d;
        if (d->codec_type == AVMEDIA_TYPE_VIDEO) {
            sws_freeContext(sws);
            sws = sws_getContext(d->width, d->height, d->pix_fmt, d->width, d->height, AV_PIX_FMT_RGBA, SWS_BILINEAR,
                                 nullptr, nullptr, nullptr);
            if (!sws) errors++;
        } else {
            AVChannelLayout stereo = AV_CHANNEL_LAYOUT_STEREO;
            if (swr_alloc_set_opts2(&swr[i], &stereo, AV_SAMPLE_FMT_FLT, 48000, &d->ch_layout, d->sample_fmt,
                                    d->sample_rate, 0, nullptr) < 0 || swr_init(swr[i]) < 0)
                errors++;
        }
    }
    AVPacket* pkt = av_packet_alloc();
    AVFrame* fr = av_frame_alloc();
    std::vector<uint8_t> rgba;
    std::vector<float> pcm;
    while (av_read_frame(fmt, pkt) >= 0) {
        AVCodecContext* d = (unsigned)pkt->stream_index < n ? dec[pkt->stream_index] : nullptr;
        if (d && avcodec_send_packet(d, pkt) < 0) errors++;
        while (d && avcodec_receive_frame(d, fr) >= 0) {
            frames[pkt->stream_index]++;
            if (d->codec_type == AVMEDIA_TYPE_VIDEO) {
                rgba.resize((size_t)fr->width * fr->height * 4);
                uint8_t* dst[4] = { rgba.data() };
                int pitch[4] = { fr->width * 4 };
                if (!sws || sws_scale(sws, fr->data, fr->linesize, 0, fr->height, dst, pitch) <= 0) errors++;
            } else {
                SwrContext* s = swr[pkt->stream_index];
                const int out = s ? swr_get_out_samples(s, fr->nb_samples) : -1;
                pcm.resize((size_t)std::max(out, 0) * 2);
                uint8_t* o[1] = { (uint8_t*)pcm.data() };
                if (out < 0 || swr_convert(s, o, out, (const uint8_t**)fr->extended_data, fr->nb_samples) < 0) errors++;
            }
        }
        av_packet_unref(pkt);
    }
    printf("%s: %u streams, frames", path.c_str(), n);
    for (unsigned i = 0; i < n; i++) {
        printf(" %ld", frames[i]);
        if (dec[i] && frames[i] == 0) errors++;
    }
    printf(", errors %ld\n", errors);
    av_frame_free(&fr);
    av_packet_free(&pkt);
    for (unsigned i = 0; i < n; i++) { avcodec_free_context(&dec[i]); swr_free(&swr[i]); }
    sws_freeContext(sws);
    avformat_close_input(&fmt);
    return errors == 0 && n > 0;
}

int main(int argc, char** argv)
{
    if (argc != 2) { fprintf(stderr, "usage: movie_check FOLDER\n"); return 2; }
    if (!kz_ff_load()) return 2;
    std::vector<std::string> movies;
    for (const auto& e : std::filesystem::recursive_directory_iterator(argv[1])) {
        std::string ext = e.path().extension().string();
        std::transform(ext.begin(), ext.end(), ext.begin(), ::tolower);
        if (e.is_regular_file() && ext == ".avi") movies.push_back(e.path().string());
    }
    std::sort(movies.begin(), movies.end());
    int bad = 0;
    for (const auto& m : movies) bad += !check(m);
    printf("movies: %zu, with problems: %d\n", movies.size(), bad);
    return bad || movies.empty() ? 1 : 0;
}
