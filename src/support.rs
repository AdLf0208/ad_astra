//! Game-facing glue for the Ad Astra wrench and pipe faces.
//!
//! Upstream's `WrenchItem.useOn` asks a `Wrenchable` block to cycle one of its
//! state properties. On the `ee172b7` SDK the block half is a declared
//! `state_properties` enum and the item half is this `ItemPart::use_on`.

use mod_api::{
    Command, CommandArgumentValue, CommandInvocation, Flow, HostSide, InteractionResult, ItemPart,
    Registrar, RunModCommandEvent, ServerHost, Text, UseOnEvent,
};

use crate::runtime::{self, Face, PipeMode};

/// Item part attached to `ad_astra:wrench`.
pub struct WrenchPart;

/// The two pipe blocks this slice declares.
const PIPES: [&str; 2] = ["ad_astra:steel_cable", "ad_astra:desh_fluid_pipe"];

#[mod_api::horizon_part]
impl ItemPart for WrenchPart {
    fn use_on(&self, host: HostSide<'_>, event: &mut UseOnEvent<'_>) -> Option<InteractionResult> {
        let HostSide::Server(host) = host else {
            return None;
        };
        on_wrench(host, event)
    }
}

/// Attach the wrench part to the declared wrench item.
pub fn register_parts(registrar: &mut dyn Registrar) {
    let key = registrar.item_key("ad_astra:wrench");
    registrar.item_part(key, WrenchPart);
}

/// One wrench click on an Ad Astra pipe: cycle the addressed face's mode.
fn on_wrench(host: &mut dyn ServerHost, event: &mut UseOnEvent<'_>) -> Option<InteractionResult> {
    let clicked = Face::from_vec(event.face)?;
    let sneaking = u32::try_from(event.player_entity_id)
        .ok()
        .and_then(|id| host.entity(id))
        .and_then(|entity| entity.is_shift_key_down(host))
        .unwrap_or(false);
    let state_text = host
        .player(event.player)
        .and_then(|player| player.level(host))
        .and_then(|level| level.block_state(host, event.pos))
        .and_then(|state| host.block_state_string(state))?;
    let block_id = state_text.split('[').next().unwrap_or(&state_text);
    if !PIPES.contains(&block_id) {
        return None;
    }
    let current = property_value(&state_text, clicked.property())?;
    let change = runtime::wrench_change(event.pos, event.hit.point, clicked, sneaking, current);
    if !host.set_block_property(event.pos, change.property, change.after.as_str()) {
        return Some(InteractionResult::Fail);
    }
    let _ = host.commands().feedback(Text::literal(format!(
        "AD_ASTRA_PIPE face={} mode={}",
        change.face.property(),
        change.after.status()
    )));
    Some(InteractionResult::Success)
}

/// Read one `connected_*` property out of a block-state string such as
/// `ad_astra:steel_cable[connected_east=normal,...]`.
fn property_value(state_text: &str, property: &str) -> Option<PipeMode> {
    let props = state_text.split_once('[')?.1.trim_end_matches(']');
    for entry in props.split(',') {
        if let Some((key, value)) = entry.split_once('=')
            && key == property
        {
            return PipeMode::parse(value);
        }
    }
    None
}

/// Declare the pipe readback command.
pub fn declare_commands(commands: &mut Vec<Command>) {
    commands.push(Command::new("adastra pipe <pos:block_pos>"));
}

/// Run `/adastra pipe <pos>`: report every face's parsed mode in fixed order.
pub fn run_command(host: &mut dyn ServerHost, event: &mut RunModCommandEvent<'_>) -> Flow {
    let invocation = event.command;
    let mut literals = invocation.literals.iter().map(String::as_str);
    match (literals.next(), literals.next()) {
        (Some("adastra"), Some("pipe")) => read_pipe(host, invocation),
        _ => Flow::Continue,
    }
}

fn read_pipe(host: &mut dyn ServerHost, invocation: &CommandInvocation) -> Flow {
    let Some(CommandArgumentValue::BlockPos([x, y, z])) = invocation.argument("pos") else {
        reply(
            host,
            "AD_ASTRA_PIPE_STATE refused: usage /adastra pipe <x> <y> <z>",
        );
        return Flow::Cancel;
    };
    let Some(level) = invocation.dimension.id(host).and_then(|id| host.level(&id)) else {
        reply(host, "AD_ASTRA_PIPE_STATE refused: dimension not loaded");
        return Flow::Cancel;
    };
    let Some(state) = level.block_state(host, [*x, *y, *z]) else {
        reply(host, "AD_ASTRA_PIPE_STATE refused: no block state");
        return Flow::Cancel;
    };
    let Some(text) = host.block_state_string(state) else {
        reply(
            host,
            "AD_ASTRA_PIPE_STATE refused: state string unavailable",
        );
        return Flow::Cancel;
    };
    let block = text.split('[').next().unwrap_or(&text);
    let modes: Vec<String> = Face::ALL
        .iter()
        .map(|face| {
            let mode = property_value(&text, face.property()).map_or_else(|| "-", PipeMode::as_str);
            format!("{}={mode}", face.property())
        })
        .collect();
    let parsed = Face::ALL
        .iter()
        .filter(|face| property_value(&text, face.property()).is_some())
        .count();
    reply(
        host,
        &format!(
            "AD_ASTRA_PIPE_STATE block={block} {parsed}/6 {}",
            modes.join(" ")
        ),
    );
    Flow::Cancel
}

fn reply(host: &mut dyn ServerHost, line: &str) {
    let _ = host.commands().feedback(Text::literal(line));
}
