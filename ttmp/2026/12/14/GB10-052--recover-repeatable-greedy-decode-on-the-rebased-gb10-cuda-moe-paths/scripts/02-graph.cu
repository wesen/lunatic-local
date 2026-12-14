#include <cuda_runtime.h>
cudaError_t probe_graph(cudaStream_t stream) {
    cudaGraph_t graph;
    cudaGraphExec_t exec;
    cudaStreamBeginCapture(stream,cudaStreamCaptureModeThreadLocal);
    cudaStreamEndCapture(stream,&graph);
    cudaGraphInstantiate(&exec,graph,0);
    cudaGraphLaunch(exec,stream);
    cudaGraphExecDestroy(exec);
    return cudaGraphDestroy(graph);
}
