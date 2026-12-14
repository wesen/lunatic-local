// Check named enum field drop order on the same compiler used by the server.
struct Label(&'static str);
impl Drop for Label {
    fn drop(&mut self) {
        println!("{}", self.0);
    }
}
enum Resources {
    Active {
        graph: Label,
        vision: Label,
        gpu: Label,
        sidecar: Label,
        model: Label,
    },
}
fn main() {
    let v = Resources::Active {
        model: Label("model"),
        sidecar: Label("sidecar"),
        gpu: Label("gpu"),
        graph: Label("graph"),
        vision: Label("vision"),
    };
    let Resources::Active { graph, vision, gpu, sidecar, model } = &v;
    println!("declared {} {} {} {} {}", graph.0, vision.0, gpu.0, sidecar.0, model.0);
    drop(v);
}
