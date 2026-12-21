// Headerless declarations for NVRTC. The native build gets them from CUDA.
using int32_t = int;
using uint32_t = unsigned;
using int64_t = long long;
using uint64_t = unsigned long long;
using uintptr_t = unsigned long long;
#define LF_ARCH __CUDA_ARCH__
#ifndef INFINITY
#define INFINITY __uint_as_float(0x7f800000u)
#endif
#ifndef INT32_MAX
#define INT32_MAX 2147483647
#endif
