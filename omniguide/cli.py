"""CLI runner for OmniGuide evaluation benchmarks."""

import asyncio
import json
import sys
from pathlib import Path
import click
import structlog

from omniguide.eval import EvaluationRunner, EVALUATION_SCENARIOS
from omniguide.database import db

logger = structlog.get_logger()


@click.group()
def cli():
    """OmniGuide CLI tools."""
    pass


@cli.command()
@click.option("--scenario", "-s", help="Run specific scenario by ID (e.g., eval_001)")
@click.option("--output", "-o", default="eval_results.json", help="Output file for results")
@click.option("--verbose", "-v", is_flag=True, help="Verbose output")
def benchmark(scenario, output, verbose):
    """Run evaluation benchmark scenarios."""
    click.echo("🚀 OmniGuide Evaluation Benchmark")
    click.echo("=" * 60)

    # Filter scenarios if specific one requested
    scenarios_to_run = EVALUATION_SCENARIOS
    if scenario:
        scenarios_to_run = [s for s in EVALUATION_SCENARIOS if s.scenario_id == scenario]
        if not scenarios_to_run:
            click.echo(f"❌ Scenario {scenario} not found", err=True)
            sys.exit(1)
    
    click.echo(f"📋 Running {len(scenarios_to_run)} scenario(s)...\n")

    runner = EvaluationRunner()
    
    async def run_benchmarks():
        return await runner.run_benchmark(scenarios_to_run)

    try:
        report = asyncio.run(run_benchmarks())
        
        # Display summary
        click.echo("\n" + "=" * 60)
        click.echo("📊 BENCHMARK RESULTS")
        click.echo("=" * 60)
        click.echo(f"Total Scenarios: {report['total_scenarios']}")
        click.echo(f"Overall Success Rate: {report['overall_success_rate']*100:.1f}%")
        click.echo(f"Benchmark Duration: {report['benchmark_latency_seconds']}s")
        click.echo(f"\nOutcome Distribution:")
        for outcome, count in report['outcome_distribution'].items():
            click.echo(f"  {outcome}: {count}")
        
        # Telemetry
        click.echo(f"\n💰 Cost & Telemetry:")
        click.echo(f"  Total LLM Calls: {report['telemetry']['total_calls']}")
        click.echo(f"  Total Cost: ${report['telemetry']['total_cost_usd']:.6f}")
        click.echo(f"  Total Tokens: {report['telemetry']['total_prompt_tokens'] + report['telemetry']['total_completion_tokens']}")
        click.echo(f"  Average Latency: {report['telemetry']['average_latency_seconds']:.3f}s")
        
        # Save report
        with open(output, "w") as f:
            json.dump(report, f, indent=2)
        
        click.echo(f"\n✅ Results saved to {output}")
        
        if verbose:
            click.echo("\n" + "=" * 60)
            click.echo("DETAILED SCENARIO RESULTS:")
            for scenario_result in report['scenarios']:
                click.echo(f"\n{scenario_result['scenario_id']}: {scenario_result['title']}")
                click.echo(f"  Outcome: {scenario_result['outcome']}")
                click.echo(f"  Steps Passed: {scenario_result['steps_passed']}/{scenario_result['steps_total']}")
                if scenario_result['escalation_occurred']:
                    click.echo(f"  Escalation: {scenario_result['escalation_reason']}")
        
        return report
    
    except Exception as e:
        click.echo(f"❌ Benchmark failed: {str(e)}", err=True)
        logger.exception("Benchmark execution error", error=str(e))
        sys.exit(1)


@cli.command()
@click.option("--json", "-j", is_flag=True, help="Output as JSON")
def status(json):
    """Display OmniGuide system status."""
    from omniguide.observability import tracker
    from omniguide.config import settings
    
    summary = tracker.get_summary()
    
    if json:
        import json as json_module
        click.echo(json_module.dumps(summary, indent=2))
    else:
        click.echo("🔍 OmniGuide System Status")
        click.echo("=" * 60)
        click.echo(f"Environment: {settings.ENVIRONMENT}")
        click.echo(f"LLM Model: {settings.LLM_MODEL}")
        click.echo(f"\n📊 Telemetry:")
        click.echo(f"  Total LLM Calls: {summary['total_calls']}")
        click.echo(f"  Total Cost: ${summary['total_cost_usd']:.6f}")
        click.echo(f"  Tokens Used: {summary['total_prompt_tokens'] + summary['total_completion_tokens']}")
        click.echo(f"  Average Latency: {summary['average_latency_seconds']:.3f}s")
        click.echo(f"  Business Actions: {summary['business_actions_executed']}")
        click.echo(f"  Success Rate: {summary['business_actions_success_rate']*100:.1f}%")


@cli.command()
def reset():
    """Reset database to seed state."""
    click.confirm("⚠️  This will reset all data. Continue?", abort=True)
    db.reset_db()
    click.echo("✅ Database reset to seed state")


@cli.command()
def list_scenarios():
    """List all available evaluation scenarios."""
    click.echo("📋 Available Evaluation Scenarios")
    click.echo("=" * 60)
    for scenario in EVALUATION_SCENARIOS:
        click.echo(f"\n{scenario.scenario_id}")
        click.echo(f"  Title: {scenario.title}")
        click.echo(f"  Description: {scenario.description}")
        click.echo(f"  Steps: {len(scenario.steps)}")


if __name__ == "__main__":
    cli()
