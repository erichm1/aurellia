import { useEffect, useState } from "react";
import { ItemIcon } from "../ui/items";
import { titled } from "../ui/tiers";
import { endGuild, endOffer, getGuilds, getMarket } from "./api";
import { Ask, Card, CharacterLink, Page, Problem, useLoad, usePages, useStaff } from "./parts";
import { number, when } from "./words";

export function MarketPage({ character }: { character?: string }) {
  const { may } = useStaff();
  const [typed, setTyped] = useState("");
  const [item, setItem] = useState("");
  useEffect(() => {
    const timer = setTimeout(() => setItem(typed), 250);
    return () => clearTimeout(timer);
  }, [typed]);
  const { rows, loaded, error, button, reload } = usePages((before) => getMarket({ item, character, before }), [item, character]);
  return (
    <Page
      title="Market"
      tools={
        <>
          <button className="btn btn-sm btn-outline-secondary" onClick={reload}>
            Refresh
          </button>
        </>
      }
    >
      {character && (
        <p>
          Only one character. <a href="#/market">Show all</a>
        </p>
      )}
      <div className="line filters">
        <input
          className="form-control form-control-sm"
          type="search"
          aria-label="Search"
          placeholder="Name of an item"
          value={typed}
          onChange={(event) => setTyped(event.target.value)}
        />
      </div>
      <Problem text={error} />
      {loaded && !rows.length ? (
        <p>No offers.</p>
      ) : (
        <Card aria-label="List">
          <div className="table-responsive">
            <table className="table table-hover">
              <thead>
                <tr>
                  <th />
                  <th>Item</th>
                  <th>Offer</th>
                  <th className="number">Quantity</th>
                  <th className="number">Gold for each</th>
                  <th>By</th>
                  <th>Until</th>
                  <th />
                </tr>
              </thead>
              <tbody>
                {rows.map((offer) => (
                  <tr key={offer.id}>
                    <td className="icon-cell">
                      <ItemIcon sprite={offer.sprite} />
                    </td>
                    <td>{titled(offer.item, offer.tier)}</td>
                    <td>{offer.buying ? "Wants to buy" : "Sells"}</td>
                    <td className="number">{number(offer.quantity)}</td>
                    <td className="number">{number(offer.price)}</td>
                    <td>
                      <CharacterLink id={offer.character} name={offer.name} />
                    </td>
                    <td>{when(offer.expires_at)}</td>
                    <td className="buttons">
                      {may("players.edit") && (
                        <Ask
                          label="End"
                          className="btn-outline-danger"
                          title={`End this offer of ${offer.name}`}
                          onDone={reload}
                          onSend={(_, reason) => endOffer(offer.id, reason)}
                        >
                          <p className="text-body-secondary">What is left of it goes back to them.</p>
                        </Ask>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </Card>
      )}
      {button && <div>{button}</div>}
    </Page>
  );
}

export function GuildsPage() {
  const { may } = useStaff();
  const { data, error, reload } = useLoad(getGuilds, []);
  return (
    <Page
      title="Guilds"
      tools={
        <>
          <button className="btn btn-sm btn-outline-secondary" onClick={reload}>
            Refresh
          </button>
        </>
      }
    >
      <Problem text={error} />
      {data?.length === 0 && <p>There are no guilds yet. Players found them from level 20.</p>}
      {!!data?.length && (
        <Card aria-label="List">
          <div className="table-responsive">
            <table className="table table-hover">
              <thead>
                <tr>
                  <th>Name</th>
                  <th>Tag</th>
                  <th className="number">Members</th>
                  <th>Leader</th>
                  <th>Message for the members</th>
                  <th>Founded</th>
                  <th />
                </tr>
              </thead>
              <tbody>
                {data.map((guild) => (
                  <tr key={guild.id}>
                    <td>{guild.name}</td>
                    <td>{guild.tag}</td>
                    <td className="number">{number(guild.members)}</td>
                    <td>{guild.character && <CharacterLink id={guild.character} name={guild.leader} />}</td>
                    <td className="wide">{guild.notice}</td>
                    <td>{when(guild.created_at)}</td>
                    <td className="buttons">
                      {may("players.punish") && (
                        <Ask label="Disband" className="btn-outline-danger" title={`Disband ${guild.name}`} onDone={reload} onSend={(_, reason) => endGuild(guild.id, reason)}>
                          <p className="text-body-secondary">All {number(guild.members)} members are without a guild then. This cannot be undone.</p>
                        </Ask>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </Card>
      )}
    </Page>
  );
}
