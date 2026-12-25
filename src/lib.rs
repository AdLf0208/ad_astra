//! Ad Astra — the one `impl Hooks` at the crate root.
//!
//! Slice 1 ports the wrench and pipe connection-mode cycling from Ad Astra
//! 1.16.26 (`WrenchItem`, `PipeBlock.onWrench`, `PipeBlock.getDirectionByVec`).
//! The pure rules live in [`runtime`]; [`support`] holds the game glue.

pub mod runtime;
pub mod support;

use mod_api::{
    Flow, Hooks, RegisterCommandsEvent, Registrar, RegistrationContext, RunModCommandEvent,
    ServerHost,
};

/// The mod instance the generated `hooks()` boxes once for the session.
#[derive(Default)]
struct Mod;

#[mod_api::horizon_mod]
impl Hooks for Mod {
    fn register(&self, registrar: &mut dyn Registrar, _context: &RegistrationContext) {
        support::register_parts(registrar);
    }

    fn register_commands(&self, _host: &mut dyn ServerHost, event: &mut RegisterCommandsEvent<'_>) {
        support::declare_commands(event.commands);
    }

    fn run_mod_command(
        &self,
        host: &mut dyn ServerHost,
        event: &mut RunModCommandEvent<'_>,
    ) -> Flow {
        support::run_command(host, event)
    }
}
