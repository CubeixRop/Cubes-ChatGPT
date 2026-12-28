#![windows_subsystem = "windows"]
use cube::{Cube, Sink};
use eframe::egui;
use std::{
    env,
    sync::{
        Arc,
        mpsc::{self, Receiver, Sender},
    },
    thread,
};
struct Stream(Sender<(String, bool)>, egui::Context);
impl Sink for Stream {
    fn push(&self, text: String) {
        let _ = self.0.send((text, false));
        self.1.request_repaint()
    }
}
struct Chat {
    cube: Arc<Cube>,
    tx: Sender<(String, bool)>,
    rx: Receiver<(String, bool)>,
    busy: bool,
    input: String,
    log: String,
}
fn var(name: &str) -> String {
    env::var(name).unwrap_or_default()
}
impl Chat {
    fn new(ctx: egui::Context) -> Self {
        let (tx, rx) = mpsc::channel();
        let cube = Cube::new();
        let client = cube.clone();
        let sender = tx.clone();
        thread::spawn(move || {
            let dir = std::path::PathBuf::from(var("LOCALAPPDATA")).join("CubePortable");
            let _ = std::fs::create_dir_all(dir.join("workspace"));
            let root = env::var("CUBE_ROOT")
                .map(Into::into)
                .unwrap_or_else(|_| dir.join("workspace"));
            let result = client.connect(
                var("CUBE_JARVIS"),
                var("CUBE_OMNI"),
                var("CUBE_MODEL"),
                dir.join("history.db").display().to_string(),
                root.display().to_string(),
                env::var("CUBE_CHAT").unwrap_or_else(|_| "default".into()),
            );
            let _ = sender.send((format!("{result}\n"), true));
            ctx.request_repaint();
        });
        Self {
            cube,
            tx,
            rx,
            busy: true,
            input: String::new(),
            log: "Checking both catalogs...\n".into(),
        }
    }
}
impl eframe::App for Chat {
    fn update(&mut self, ctx: &egui::Context, _: &mut eframe::Frame) {
        while let Ok((text, done)) = self.rx.try_recv() {
            self.log.push_str(&text);
            if done {
                self.busy = false
            }
        }
        egui::TopBottomPanel::bottom("compose").show(ctx, |ui| {
            ui.add_space(10.);
            ui.horizontal(|ui| {
                let field = ui.add(
                    egui::TextEdit::singleline(&mut self.input)
                        .hint_text("Message Cube")
                        .desired_width((ui.available_width() - 90.).max(50.)),
                );
                let send = ui
                    .add_enabled(!self.busy, egui::Button::new("Send"))
                    .clicked()
                    || field.lost_focus() && ui.input(|i| i.key_pressed(egui::Key::Enter));
                if send && !self.busy && !self.input.trim().is_empty() {
                    let message = std::mem::take(&mut self.input);
                    self.log += &format!("\nYou: {message}\n\nCube: ");
                    self.busy = true;
                    let client = self.cube.clone();
                    let tx = self.tx.clone();
                    let ctx = ctx.clone();
                    thread::spawn(move || {
                        let result = client.ask(message, Box::new(Stream(tx.clone(), ctx.clone())));
                        let _ = tx.send((format!("{result}\n"), true));
                        ctx.request_repaint()
                    });
                    field.request_focus();
                }
            });
            ui.add_space(10.);
        });
        egui::CentralPanel::default().show(ctx, |ui| {
            ui.heading(concat!("Cube GPT ", env!("CARGO_PKG_VERSION")));
            ui.separator();
            egui::ScrollArea::vertical()
                .stick_to_bottom(true)
                .show(ui, |ui| {
                    ui.add(egui::Label::new(&self.log).wrap().selectable(true));
                });
        });
    }
}
fn main() -> eframe::Result {
    eframe::run_native(
        "Cube GPT",
        Default::default(),
        Box::new(|cc| Ok(Box::new(Chat::new(cc.egui_ctx.clone())))),
    )
}
