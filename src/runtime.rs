//! Pure rules for the Ad Astra wrench and pipe connection-mode cycling.
//!
//! Upstream behaviour (`WrenchItem.useOn`, `PipeBlock.onWrench`,
//! `PipeBlock.getDirectionByVec` at upstream commit `45abf0ec`): a wrench
//! click on a pipe cycles the enum property of one face (`none`, `normal`,
//! `insert`, `extract`). The face comes from the click point's 2/16 edge
//! thresholds, falling back to the clicked face (or its opposite while
//! sneaking). No `mod_api` types live here: every rule is unit-testable alone.

/// The connection mode of one pipe face (`PipeProperty` upstream).
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum PipeMode {
    /// No connection on this face.
    None,
    /// Bidirectional connection (`NORMAL`).
    Normal,
    /// Insert-only connection (`INSERT`).
    Insert,
    /// Extract-only connection (`EXTRACT`).
    Extract,
}

impl PipeMode {
    /// The four lowercase state values, in upstream cycle order.
    pub const VALUES: [&'static str; 4] = ["none", "normal", "insert", "extract"];

    /// The next mode in upstream's `state.cycle(property)` order.
    #[must_use]
    pub const fn cycle(self) -> Self {
        match self {
            Self::None => Self::Normal,
            Self::Normal => Self::Insert,
            Self::Insert => Self::Extract,
            Self::Extract => Self::None,
        }
    }

    /// The lowercase block-state value of this mode.
    #[must_use]
    pub const fn as_str(self) -> &'static str {
        match self {
            Self::None => "none",
            Self::Normal => "normal",
            Self::Insert => "insert",
            Self::Extract => "extract",
        }
    }

    /// Parse a lowercase block-state value, or `None` for anything else.
    #[must_use]
    pub fn parse(value: &str) -> Option<Self> {
        match value {
            "none" => Some(Self::None),
            "normal" => Some(Self::Normal),
            "insert" => Some(Self::Insert),
            "extract" => Some(Self::Extract),
            _ => None,
        }
    }

    /// The short status word shown to the player after the cycle.
    #[must_use]
    pub const fn status(self) -> &'static str {
        self.as_str()
    }
}

/// The six directions of a pipe face, with the upstream `connected_*` property
/// names and their unit vectors.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Face {
    Down,
    Up,
    North,
    South,
    West,
    East,
}

impl Face {
    /// All six faces in property-name order.
    pub const ALL: [Self; 6] = [
        Self::Down,
        Self::Up,
        Self::North,
        Self::South,
        Self::West,
        Self::East,
    ];

    /// The `connected_*` block-state property name for this face.
    #[must_use]
    pub const fn property(self) -> &'static str {
        match self {
            Self::Down => "connected_down",
            Self::Up => "connected_up",
            Self::North => "connected_north",
            Self::South => "connected_south",
            Self::West => "connected_west",
            Self::East => "connected_east",
        }
    }

    /// The unit vector of this face (Minecraft's `Direction` convention:
    /// north is -Z, south is +Z, west is -X, east is +X).
    #[must_use]
    pub const fn vec(self) -> [i32; 3] {
        match self {
            Self::Down => [0, -1, 0],
            Self::Up => [0, 1, 0],
            Self::North => [0, 0, -1],
            Self::South => [0, 0, 1],
            Self::West => [-1, 0, 0],
            Self::East => [1, 0, 0],
        }
    }

    /// Convert a clicked-face unit vector to a `Face`.
    #[must_use]
    pub fn from_vec(vec: [i32; 3]) -> Option<Self> {
        match vec {
            [0, -1, 0] => Some(Self::Down),
            [0, 1, 0] => Some(Self::Up),
            [0, 0, -1] => Some(Self::North),
            [0, 0, 1] => Some(Self::South),
            [-1, 0, 0] => Some(Self::West),
            [1, 0, 0] => Some(Self::East),
            _ => None,
        }
    }

    /// The opposite face (`Direction.getOpposite`).
    #[must_use]
    pub const fn opposite(self) -> Self {
        match self {
            Self::Down => Self::Up,
            Self::Up => Self::Down,
            Self::North => Self::South,
            Self::South => Self::North,
            Self::West => Self::East,
            Self::East => Self::West,
        }
    }
}

/// The 2-pixel margin of an edge hit, in block units (`2f / 16f` upstream).
const EDGE_MARGIN: f64 = 2.0 / 16.0;

/// Which face's `connected_*` property a wrench click addresses
/// (`PipeBlock.getDirectionByVec`, plus the `onWrench` sneak fallback).
#[must_use]
pub fn face_from_hit(pos: [i32; 3], hit: [f64; 3], clicked: Face, sneaking: bool) -> Face {
    let rel = [
        hit[0] - f64::from(pos[0]),
        hit[1] - f64::from(pos[1]),
        hit[2] - f64::from(pos[2]),
    ];
    if rel[0] < EDGE_MARGIN {
        Face::West
    } else if rel[0] > 1.0 - EDGE_MARGIN {
        Face::East
    } else if rel[2] < EDGE_MARGIN {
        Face::North
    } else if rel[2] > 1.0 - EDGE_MARGIN {
        Face::South
    } else if rel[1] < EDGE_MARGIN {
        Face::Down
    } else if rel[1] > 1.0 - EDGE_MARGIN {
        Face::Up
    } else if sneaking {
        clicked.opposite()
    } else {
        clicked
    }
}

/// The outcome of one wrench click on a pipe: which property changed and to what.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub struct WrenchChange {
    pub face: Face,
    pub property: &'static str,
    pub before: PipeMode,
    pub after: PipeMode,
}

/// Resolve one wrench click against the current mode of the addressed face.
#[must_use]
pub fn wrench_change(
    pos: [i32; 3],
    hit: [f64; 3],
    clicked: Face,
    sneaking: bool,
    current: PipeMode,
) -> WrenchChange {
    let face = face_from_hit(pos, hit, clicked, sneaking);
    WrenchChange {
        face,
        property: face.property(),
        before: current,
        after: current.cycle(),
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn cycle_advances_all_four_modes_and_wraps() {
        assert_eq!(PipeMode::None.cycle(), PipeMode::Normal);
        assert_eq!(PipeMode::Normal.cycle(), PipeMode::Insert);
        assert_eq!(PipeMode::Insert.cycle(), PipeMode::Extract);
        assert_eq!(PipeMode::Extract.cycle(), PipeMode::None);
    }

    #[test]
    fn parse_accepts_only_the_four_state_values() {
        for value in PipeMode::VALUES {
            assert_eq!(PipeMode::parse(value).map(PipeMode::as_str), Some(value));
        }
        assert_eq!(PipeMode::parse("on"), None);
        assert_eq!(PipeMode::parse("NORMAL"), None);
    }

    #[test]
    fn hit_near_west_edge_selects_west() {
        assert_eq!(
            face_from_hit([10, 64, -3], [10.05, 64.5, -2.5], Face::Up, false),
            Face::West
        );
    }

    #[test]
    fn hit_near_east_edge_selects_east() {
        assert_eq!(
            face_from_hit([10, 64, -3], [10.95, 64.5, -2.5], Face::Up, false),
            Face::East
        );
    }

    #[test]
    fn hit_near_north_edge_selects_north() {
        assert_eq!(
            face_from_hit([10, 64, -3], [10.5, 64.5, -2.95], Face::Up, false),
            Face::North
        );
    }

    #[test]
    fn hit_near_south_edge_selects_south() {
        assert_eq!(
            face_from_hit([10, 64, -3], [10.5, 64.5, -2.05], Face::Up, false),
            Face::South
        );
    }

    #[test]
    fn hit_near_bottom_and_top_select_down_and_up() {
        assert_eq!(
            face_from_hit([10, 64, -3], [10.5, 64.05, -2.5], Face::North, false),
            Face::Down
        );
        assert_eq!(
            face_from_hit([10, 64, -3], [10.5, 64.95, -2.5], Face::North, false),
            Face::Up
        );
    }

    #[test]
    fn center_hit_uses_clicked_face_or_its_opposite_when_sneaking() {
        let center = [10.5, 64.5, -2.5];
        assert_eq!(
            face_from_hit([10, 64, -3], center, Face::East, false),
            Face::East
        );
        assert_eq!(
            face_from_hit([10, 64, -3], center, Face::East, true),
            Face::West
        );
        assert_eq!(Face::East.property(), "connected_east");
        assert_eq!(Face::North.vec(), [0, 0, -1]);
        assert_eq!(Face::from_vec([0, 1, 0]), Some(Face::Up));
    }

    #[test]
    fn wrench_change_reports_the_new_mode_and_status() {
        let change = wrench_change(
            [10, 64, -3],
            [11.0, 64.5, -2.5],
            Face::Up,
            false,
            PipeMode::Normal,
        );
        assert_eq!(change.face, Face::East);
        assert_eq!(change.property, "connected_east");
        assert_eq!(change.before, PipeMode::Normal);
        assert_eq!(change.after, PipeMode::Insert);
        assert_eq!(change.after.status(), "insert");
    }
}
