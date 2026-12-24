//! Native view for ajazz tui. The Python host owns validation and persistence.
use crossterm::event::{self, Event, KeyCode, KeyEventKind, KeyModifiers};
use ratatui::{
    Frame,
    layout::Rect,
    style::{Color, Stylize},
    text::{Line, Span},
    widgets::{Block, BorderType, Paragraph},
};
type Tile = Option<(String, String)>;
use std::{
    env, fs, io,
    time::{Duration, Instant},
};

const ACCENT: Color = Color::Rgb(234, 76, 81);
const DIM: Color = Color::Rgb(119, 140, 171);
const EDGE: Color = Color::Rgb(57, 74, 101);
const WHITE: Color = Color::Rgb(225, 234, 248);
const TRAVEL: f32 = 0.145;

fn moved(i: usize, code: KeyCode, cols: usize, len: usize) -> usize {
    match code {
        KeyCode::Left | KeyCode::Char('h') if i % cols != 0 => i - 1,
        KeyCode::Right | KeyCode::Char('l') if (i + 1) % cols != 0 => i + 1,
        KeyCode::Up | KeyCode::Char('k') if i >= cols => i - cols,
        KeyCode::Down | KeyCode::Char('j') if i + cols < len => i + cols,
        _ => i,
    }
}

struct Deck {
    cols: usize,
    keys: Vec<Tile>,
    index: usize,
    previous: usize,
    plain: bool,
}

impl Deck {
    fn draw(&self, frame: &mut Frame, phase: f32) {
        let area = frame.area();
        let (w, h) = (area.width.min(4096), area.height);
        let rows = self.keys.len() / self.cols;
        let color = |c| if self.plain { Color::Reset } else { c };
        let line = |y| Rect::new(1, y, w.saturating_sub(2), 1);
        if w < self.cols as u16 * 6 + 2 || h < 10 {
            frame.render_widget("Enlarge terminal · q quit", area);
            return;
        }
        let count = self.keys.iter().filter(|v| v.is_some()).count();
        let header = Line::from(vec![
            " ▂▄▆ ".fg(color(ACCENT)),
            "AJAZZ  ".bold().fg(color(WHITE)),
            format!("{} × {}    /    {count} assigned", self.cols, rows).fg(color(DIM)),
        ]);
        frame.render_widget(header, line(0));
        let height = ((h - 5) / rows as u16).clamp(3, 5);
        let visible = usize::from((h - 5) / height).min(rows);
        let top = (self.index / self.cols + 1).saturating_sub(visible);
        let axis = |col: usize| 1 + (w - 2) * col as u16 / self.cols as u16;
        let center = |i: usize| (axis(i % self.cols) + axis(i % self.cols + 1)) / 2;
        let x = center(self.previous) as f32;
        let cursor = x + (center(self.index) as f32 - x) * (1.0 - (1.0 - phase).powi(3));
        for col in 1..w - 1 {
            let distance = (col as f32 - cursor).abs();
            let (glyph, tint) = if distance < 1.6 {
                ("━", ACCENT)
            } else if distance < 4.0 {
                ("─", DIM)
            } else {
                ("─", EDGE)
            };
            frame.render_widget(glyph.fg(color(tint)), Rect::new(col, 1, 1, 1));
        }
        for i in top * self.cols..(top + visible) * self.cols {
            let slot = &self.keys[i];
            let row = i / self.cols - top;
            let col = i % self.cols;
            let rect = Rect::new(
                axis(col),
                2 + row as u16 * height,
                axis(col + 1) - axis(col),
                height,
            );
            let active = i == self.index;
            let border = if active && phase < 0.5 {
                WHITE
            } else if active {
                ACCENT
            } else if i == self.previous && phase < 1.0 {
                DIM
            } else {
                EDGE
            };
            let label = slot.as_ref().map_or("·", |v| v.0.as_str());
            let title = format!(" {}{:02} ", if active { "▶" } else { "" }, i + 1);
            let block = Block::bordered()
                .border_type(BorderType::Rounded)
                .border_style(color(border))
                .title(Span::raw(title).fg(color(if active { ACCENT } else { DIM })));
            let tile = Paragraph::new(label)
                .centered()
                .fg(color(if active {
                    ACCENT
                } else if slot.is_none() {
                    DIM
                } else {
                    WHITE
                }))
                .block(block.padding(ratatui::widgets::Padding::top((height - 3) / 2)));
            frame.render_widget(tile, rect);
        }
        let y = 2 + height * visible as u16;
        let detail = self.keys[self.index]
            .as_ref()
            .map_or("Unassigned", |v| v.1.as_str());
        frame.render_widget(
            format!(" Key {} · {detail}", self.index + 1)
                .fg(color(ACCENT))
                .bold(),
            line(y),
        );
        frame.render_widget(
            " Arrows / hjkl  Move    Enter  Edit    r  Reload    q  Quit".fg(color(DIM)),
            line(y + 1),
        );
    }

    fn run(&mut self, term: &mut ratatui::DefaultTerminal, motion: bool) -> io::Result<char> {
        let mut start = None::<Instant>;
        loop {
            let phase = start.map_or(1.0, |t| (t.elapsed().as_secs_f32() / TRAVEL).min(1.0));
            term.draw(|f| self.draw(f, phase))?;
            if phase < 1.0 && !event::poll(Duration::from_millis(16))? {
                continue;
            }
            let Event::Key(key) = event::read()? else {
                continue;
            };
            if key.kind == KeyEventKind::Release {
                continue;
            }
            match key.code {
                KeyCode::Char('q') | KeyCode::Esc => return Ok('q'),
                KeyCode::Char('c' | 'd') if key.modifiers.contains(KeyModifiers::CONTROL) => {
                    return Ok('q');
                }
                KeyCode::Char('e') | KeyCode::Enter => return Ok('e'),
                KeyCode::Char('r') => return Ok('r'),
                code => {
                    let next = moved(self.index, code, self.cols, self.keys.len());
                    if next != self.index {
                        self.previous = self.index;
                        self.index = next;
                        start = motion.then(Instant::now);
                    }
                }
            }
        }
    }
}

fn main() -> io::Result<()> {
    if env::args().nth(1).as_deref() != Some("--session") {
        return Err(io::Error::other("Launch with ajazz tui"));
    }
    let path = env::args_os()
        .nth(2)
        .ok_or_else(|| io::Error::other("Launch with ajazz tui"))?;
    let (cols, index, keys, motion): (usize, usize, Vec<Tile>, bool) =
        serde_json::from_slice(&fs::read(&path)?)?;
    if !(1..=12).contains(&cols)
        || keys.len() % cols != 0
        || keys.len() > 8 * cols
        || index >= keys.len()
    {
        return Err(io::Error::other("Invalid layout"));
    }
    let plain = env::var_os("NO_COLOR").is_some();
    let mut deck = Deck {
        cols,
        keys,
        index,
        previous: index,
        plain,
    };
    let mut terminal = ratatui::init();
    let result = deck.run(&mut terminal, motion && !plain);
    ratatui::restore();
    fs::write(path, format!("{} {}", result?, deck.index + 1))
}

#[test]
fn edges_do_not_wrap() {
    assert_eq!(moved(4, KeyCode::Right, 5, 15), 4);
    assert_eq!(moved(5, KeyCode::Left, 5, 15), 5);
    assert_eq!(moved(17, KeyCode::Down, 6, 24), 23);
    assert_eq!(moved(23, KeyCode::Down, 6, 24), 23);
}
