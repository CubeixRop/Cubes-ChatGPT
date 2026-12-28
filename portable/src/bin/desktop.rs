#![windows_subsystem = "windows"]
use cube::{Catalog, Cube, Sink, discover_models};
use eframe::egui;
use std::{
    env,
    sync::{
        Arc,
        mpsc::{self, Receiver, Sender},
    },
    thread,
};
enum Event {
    Models(Option<Arc<Catalog>>),
    Connection(String),
    Text(String),
    Finished(String),
}
struct Stream(Sender<Event>, egui::Context);
impl Sink for Stream {
    fn push(&self, text: String) {
        let _ = self.0.send(Event::Text(text));
        self.1.request_repaint()
    }
}
#[derive(Default)]
struct SignIn {
    jarvis: String,
    omni: String,
    model: String,
    catalog: Option<Arc<Catalog>>,
    models: Vec<String>,
    error: String,
}

impl SignIn {
    fn credentials(&self) -> Option<[String; 2]> {
        let a = self.jarvis.trim();
        let b = self.omni.trim();
        if a == b {
            return None;
        }
        Some([a.into(), b.into()])
    }
}

struct Chat {
    cube: Arc<Cube>,
    tx: Sender<Event>,
    rx: Receiver<Event>,
    sign_in: Option<SignIn>,
    busy: bool,
    input: String,
    log: String,
}
fn var(name: &str) -> String {
    env::var(name).unwrap_or_default()
}
impl Chat {
    fn new() -> Self {
        let (tx, rx) = mpsc::channel();
        Self {
            cube: Cube::new(),
            tx,
            rx,
            sign_in: Some(SignIn::default()),
            busy: false,
            input: String::new(),
            log: String::new(),
        }
    }
    fn load_models(&mut self, ctx: egui::Context, [jarvis, omni]: [String; 2]) {
        self.busy = true;
        let sender = self.tx.clone();
        thread::spawn(move || {
            let _ = sender.send(Event::Models(discover_models(jarvis, omni).ok()));
            ctx.request_repaint();
        });
    }
    fn connect(&mut self, ctx: egui::Context, catalog: Arc<Catalog>, model: String) {
        self.busy = true;
        let client = self.cube.clone();
        let sender = self.tx.clone();
        thread::spawn(move || {
            let dir = std::path::PathBuf::from(var("LOCALAPPDATA")).join("CubePortable");
            let _ = std::fs::create_dir_all(dir.join("workspace"));
            let root = env::var("CUBE_ROOT")
                .map(Into::into)
                .unwrap_or_else(|_| dir.join("workspace"));
            let result = client.connect(
                catalog,
                model,
                dir.join("history.db").display().to_string(),
                root.display().to_string(),
                env::var("CUBE_CHAT").unwrap_or_else(|_| "default".into()),
            );
            let _ = sender.send(Event::Connection(result));
            ctx.request_repaint();
        });
    }
    fn handle(&mut self, event: Event) {
        match event {
            Event::Models(catalog) => {
                self.busy = false;
                if let Some(form) = &mut self.sign_in {
                    let Some(catalog) = catalog else {
                        form.error = "No catalog available. Check your key and connection.".into();
                        return;
                    };
                    form.jarvis.clear();
                    form.omni.clear();
                    form.models = catalog.models();
                    let preferred = var("CUBE_MODEL");
                    form.model = form
                        .models
                        .iter()
                        .find(|id| **id == preferred)
                        .or_else(|| form.models.first())
                        .cloned()
                        .unwrap_or_default();
                    form.error.clear();
                    form.catalog = Some(catalog);
                }
            }
            Event::Connection(result) => {
                self.busy = false;
                if result.starts_with("Error:") {
                    if let Some(form) = &mut self.sign_in {
                        form.error = result;
                    }
                } else {
                    self.sign_in = None;
                    self.log = format!("{result}\n");
                }
            }
            Event::Text(text) => self.log.push_str(&text),
            Event::Finished(status) => {
                self.log.push_str(&status);
                self.log.push('\n');
                self.busy = false;
            }
        }
    }
    fn login_panel(&mut self, ctx: &egui::Context) {
        let Some(form) = &mut self.sign_in else {
            return;
        };
        let mut request = None;
        let mut choice = None;
        egui::CentralPanel::default().show(ctx, |ui| {
            egui::ScrollArea::vertical().show(ui, |ui| {
                ui.add_space(24.0);
                ui.vertical_centered(|ui| {
                    ui.set_max_width(396.0);
                    ui.heading(concat!("Cube GPT ", env!("CARGO_PKG_VERSION")));
                    ui.add_space(12.0);
                    if form.catalog.is_some() {
                        ui.label("Model catalog");
                        ui.label("Existing chats keep their saved model. This selection applies to new chats.");
                        egui::ComboBox::from_id_salt("catalog")
                            .width(ui.available_width()).selected_text(&form.model).show_ui(ui, |ui| {
                                for id in &form.models {
                                    ui.selectable_value(&mut form.model, id.clone(), id);
                                }
                            });
                        ui.add_space(10.0);
                        if ui.button("Connect").clicked() {
                            choice = form.catalog.take().map(|c| (c, form.model.clone()));
                        } else if ui.link("Change provider keys").clicked() {
                            *form = SignIn::default();
                        }
                    } else {
                        ui.label("Enter a JarvisAI or OmniAI key. One is enough. Keys are not saved.");
                        ui.add_space(12.0);
                        ui.add_enabled_ui(!self.busy, |ui| {
                            for (label, field) in [
                                ("JarvisAI API key", &mut form.jarvis),
                                ("OmniAI API key", &mut form.omni),
                            ] {
                                ui.label(label);
                                ui.add(
                                    egui::TextEdit::singleline(field)
                                        .password(true)
                                        .desired_width(f32::INFINITY),
                                );
                                ui.add_space(8.0);
                            }
                            if ui.button("Load models").clicked() {
                                if let Some(keys) = form.credentials() {
                                    request = Some(keys);
                                } else {
                                    form.error = if form.jarvis.trim().is_empty() {
                                        "Enter a JarvisAI or OmniAI API key."
                                    } else {
                                        "Use a different API key for each provider."
                                    }.into();
                                }
                            }
                            if (env::var_os("CUBE_JARVIS").is_some()
                                || env::var_os("CUBE_OMNI").is_some())
                                && ui.link("Load models using environment credentials").clicked()
                            {
                                request = Some([var("CUBE_JARVIS"), var("CUBE_OMNI")]);
                            }
                        });
                    }
                    if self.busy {
                        ui.spinner();
                        ui.label("Checking available models...");
                    } else if !form.error.is_empty() {
                        ui.colored_label(ui.visuals().error_fg_color, &form.error);
                    }
                });
            });
        });
        if let Some(keys) = request {
            self.load_models(ctx.clone(), keys);
        } else if let Some((catalog, model)) = choice {
            self.connect(ctx.clone(), catalog, model);
        }
    }
}
impl eframe::App for Chat {
    fn update(&mut self, ctx: &egui::Context, _: &mut eframe::Frame) {
        while let Ok(event) = self.rx.try_recv() {
            self.handle(event);
        }
        if self.sign_in.is_some() {
            self.login_panel(ctx);
            return;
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
                        let _ = tx.send(Event::Finished(result));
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
        Box::new(|_| Ok(Box::new(Chat::new()))),
    )
}

#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn credentials_stay_in_the_form_until_connected() {
        let mut app = Chat::new();
        assert!(!app.busy && app.log.is_empty());
        let form = app.sign_in.as_mut().unwrap();
        assert!(form.jarvis.is_empty() && form.omni.is_empty());
        assert!(form.credentials().is_none());
        form.omni = " second-fixture ".into();
        assert_eq!(form.credentials().unwrap(), ["", "second-fixture"]);
        form.omni = "  ".into();
        form.jarvis = " first-fixture ".into();
        assert_eq!(form.credentials().unwrap(), ["first-fixture", ""]);
        form.omni = "first-fixture".into();
        assert!(form.credentials().is_none());
        form.omni = "second-fixture".into();
        assert_eq!(
            form.credentials().unwrap(),
            ["first-fixture", "second-fixture"]
        );
        let ctx = egui::Context::default();
        let frame = ctx.run(Default::default(), |ctx| app.login_panel(ctx));
        let rendered = format!("{:?}", frame.shapes);
        assert!(!rendered.contains("first-fixture") && !rendered.contains("second-fixture"));
        app.handle(Event::Connection("Error: No catalog available".into()));
        assert!(app.sign_in.is_some() && app.log.is_empty() && !app.busy);
        app.handle(Event::Connection("model | 2/2 catalogs".into()));
        assert!(app.sign_in.is_none());
        assert_eq!(app.log, "model | 2/2 catalogs\n");
    }
}
